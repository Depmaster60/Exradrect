import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sqlite3
import stat
import time
import uuid
from .model import validate, valid_id
from .profile_events import allowed_event


def _redirected(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_reparse_tag', 0) & 0x20000000)


def private_file(path):
    """Manager-owned metadata and sidecars must have a single regular file name."""
    try:
        info = Path(path).lstat()
    except FileNotFoundError:
        return
    if _redirected(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        raise ValueError('Файл хранилища ссылается на другой объект.')


def private_database(path):
    for suffix in ('', '-wal', '-shm', '-journal'):
        private_file(str(path) + suffix)


def safe_tree(root, *, private=False):
    """Validate before browser access, archive reads, or destructive traversal."""
    root = Path(root)
    try:
        info = root.lstat()
    except FileNotFoundError:
        return
    if _redirected(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError('Небезопасный каталог профиля.')
    stack = [root]
    links = {}
    while stack:
        with os.scandir(stack.pop()) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                if _redirected(info):
                    raise ValueError('Ссылки и junction внутри данных не допускаются.')
                if stat.S_ISDIR(info.st_mode):
                    stack.append(entry.path)
                elif private:
                    # On Windows DirEntry.stat() does not supply a file index or link count.
                    info = os.stat(entry.path, follow_symlinks=False) if os.name == 'nt' else info
                    if not stat.S_ISREG(info.st_mode) or _redirected(info):
                        raise ValueError('Неожиданный объект в каталоге профиля.')
                    if info.st_nlink > 1:
                        key = (info.st_dev, info.st_ino)
                        links[key] = links.get(key, info.st_nlink) - 1
    if any(links.values()):
        raise ValueError('Файл профиля имеет жёсткую ссылку за пределами его каталога.')


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        for name in ('profiles', 'backups', 'staging'):
            p = self.root / name
            p.mkdir(exist_ok=True)
            if p.is_symlink() or p.is_junction():
                raise ValueError('Каталог хранилища не должен быть ссылкой.')
        private_database(self.root / 'metadata.sqlite')
        for suffix in ('', '.1', '.2', '.3'):
            private_file(self.root / ('events.jsonl' + suffix))
        self.db = sqlite3.connect(self.root / 'metadata.sqlite')
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        version = self.db.execute('PRAGMA user_version').fetchone()[0]
        if version > 2:
            raise ValueError('База создана более новой версией Exradrect.')
        if version == 0:
            self.db.executescript('''BEGIN IMMEDIATE;
            CREATE TABLE profiles(id TEXT PRIMARY KEY, config TEXT NOT NULL,
                created REAL NOT NULL, modified REAL NOT NULL, last_launch REAL,
                state TEXT NOT NULL DEFAULT 'stopped', tracked TEXT NOT NULL DEFAULT '[]',
                trashed REAL, clean INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE history(profile_id TEXT NOT NULL, revision INTEGER NOT NULL,
                config TEXT NOT NULL, created REAL NOT NULL,
                PRIMARY KEY(profile_id,revision));
            PRAGMA user_version=1;
            COMMIT;''')
        if version < 2:
            self.db.executescript('''BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS templates(id TEXT PRIMARY KEY, name TEXT NOT NULL, config TEXT NOT NULL);
            PRAGMA user_version=2;
            COMMIT;''')
        self.db.execute('CREATE TABLE IF NOT EXISTS workspace_folders(name TEXT PRIMARY KEY, icon TEXT, color TEXT)')
        self.log = logging.getLogger('exradrect.' + str(id(self)))
        self.log.setLevel(logging.INFO)
        self.log.propagate = False
        handler = RotatingFileHandler(self.root/'events.jsonl', maxBytes=262144,
                                      backupCount=3, encoding='utf-8')
        self.log.addHandler(handler)

    def event(self, action, pid):
        if allowed_event(action, pid):
            self.log.info(json.dumps({'time': time.time(), 'event': action, 'profile': pid}))

    def path(self, pid):
        p = self.root/'profiles'/valid_id(pid)
        if p.resolve() != p or p.is_symlink() or p.is_junction():
            raise ValueError('Небезопасный каталог профиля.')
        return p

    def get(self, pid):
        valid_id(pid)
        row = self.db.execute('SELECT * FROM profiles WHERE id=?', (pid,)).fetchone()
        if row is None:
            raise ValueError('Профиль не найден.')
        return dict(row)

    def list(self, trash=False):
        return [dict(r) for r in self.db.execute(
            'SELECT * FROM profiles WHERE trashed IS ' + ('NOT NULL' if trash else 'NULL') +
            ' ORDER BY modified DESC')]

    def create_many(self, configs):
        if not isinstance(configs, list) or not 1 <= len(configs) <= 500:
            raise ValueError('Допускается 1–500 конфигураций за операцию.')
        checked = []
        for i, c in enumerate(configs):
            try:
                checked.append(validate(c))
            except (ValueError, TypeError) as e:
                raise ValueError(f'Строка {i+1}: {e}') from e
        ids = []
        with self.db:
            for c in checked:
                pid = str(uuid.uuid4())
                self._insert_profile(pid,c)
                ids.append(pid)
        for pid in ids:
            self.event('created', pid)
        return ids

    def _insert_profile(self,pid,config):
        now=time.time()
        body=json.dumps(config,ensure_ascii=False)
        self.db.execute('INSERT INTO profiles(id,config,created,modified) VALUES(?,?,?,?)',(pid,body,now,now))
        self.db.execute('INSERT INTO history VALUES(?,?,?,?)',(pid,1,body,now))

    def update(self, pid, cfg, *, expected_config=None):
        body = json.dumps(validate(cfg), ensure_ascii=False)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if expected_config is not None:
                row = self.get(pid)
                if row['trashed'] is not None or row['state'] != 'stopped':
                    raise ValueError('Для изменения настроек нужен остановленный профиль вне корзины.')
                if row['config'] != expected_config:
                    raise ValueError('Настройки профиля изменились во время сохранения. Повторите сохранение.')
                if body == row['config']:
                    return
            self._write_revision(pid,body)
        self.event('configuration_updated', pid)

    def state(self, pid, state, tracked=None, clean=None):
        with self.db:
            self.db.execute('UPDATE profiles SET state=? WHERE id=?', (state,pid))
            if tracked is not None:
                self.db.execute('UPDATE profiles SET tracked=? WHERE id=?', (json.dumps(tracked),pid))
            if clean is not None:
                self.db.execute('UPDATE profiles SET clean=? WHERE id=?', (int(clean),pid))

    def update_many(self, changes):
        """Commit configurations and their history together, or roll back all."""
        checked = []
        seen = set()
        for pid, cfg in changes:
            valid_id(pid)
            if pid in seen:
                raise ValueError('Профиль повторяется в операции.')
            seen.add(pid)
            self.get(pid)
            checked.append((pid, json.dumps(validate(cfg), ensure_ascii=False)))
        with self.db:
            for pid, body in checked:
                self._write_revision(pid,body)
        for pid, _ in checked:
            self.event('configuration_updated', pid)

    def _write_revision(self, pid, body):
        now = time.time()
        revision = self.db.execute('SELECT COALESCE(MAX(revision),0)+1 FROM history WHERE profile_id=?',
                                   (pid,)).fetchone()[0]
        self.db.execute('UPDATE profiles SET config=?,modified=? WHERE id=?', (body,now,pid))
        self.db.execute('INSERT INTO history VALUES(?,?,?,?)', (pid,revision,body,now))

    def change_folder(self, original, name, icon=None, color=None, selected=()):
        """Update the folder and every affected current configuration in one transaction."""
        if name is not None and (not name.strip() or name != name.strip() or
                                 len(name)>120 or name.casefold() in ('все папки','все профили')):
            raise ValueError('Введите другое название папки длиной до 120 символов.')
        if original is None and name is None:
            raise ValueError('Выберите папку.')
        changed = []
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            names = {r[0] for r in self.db.execute("""SELECT name FROM workspace_folders
                       UNION SELECT json_extract(config,'$.folder') FROM profiles""") if r[0]}
            if original is not None and original not in names:
                raise ValueError('Папка уже удалена или переименована.')
            if name and any(n != original and n.casefold()==name.casefold() for n in names):
                raise ValueError('Папка с таким названием уже есть.')
            if original is None:
                rows = [self.get(pid) for pid in selected]
                if any(r['trashed'] is not None for r in rows):
                    raise ValueError('Сначала восстановите выбранный профиль из корзины.')
            elif original != name:
                rows = self.db.execute("SELECT * FROM profiles WHERE json_extract(config,'$.folder')=?",
                                       (original,)).fetchall()
            else:
                rows = []
            for row in rows:
                if row['state'] not in ('stopped','recovery'):
                    raise ValueError('Закройте работающие профили в этой папке и дождитесь завершения операций.')
                config = json.loads(row['config'])
                config['folder'] = name or ''
                self._write_revision(row['id'],json.dumps(config,ensure_ascii=False))
                changed.append(row['id'])
            if original is not None:
                self.db.execute('DELETE FROM workspace_folders WHERE name=?',(original,))
            if name is not None:
                self.db.execute('INSERT INTO workspace_folders VALUES(?,?,?)',(name,icon,color))
        for pid in changed:
            self.event('configuration_updated',pid)

    def close(self):
        self.db.close()
        for h in list(self.log.handlers):
            h.close(); self.log.removeHandler(h)

import json
import shutil
import time
from urllib.parse import urlsplit, urlunsplit
from .archives import atomic_write
from .store import safe_tree


class Profiles:
    def __init__(self, store, lifecycle):
        self.store, self.life = store, lifecycle

    def edit(self, pid, cfg):
        from .proxy_settings import keep_webrtc_compatible

        self.life.idle(pid)
        cfg = dict(cfg)
        keep_webrtc_compatible(cfg)
        self.store.update(pid, cfg)

    def edit_draft(self, pid, original, edited):
        """Merge independent form edits; reject two changes to the same field."""
        from .proxy_settings import keep_webrtc_compatible
        self.life.idle(pid)
        snapshot = self.store.get(pid)['config']
        current = json.loads(snapshot)
        for key, value in edited.items():
            if value == original.get(key):
                continue
            if current.get(key) not in (original.get(key), value):
                raise ValueError('Это поле уже изменено в другом окне. Откройте актуальные настройки профиля.')
            current[key] = value
        keep_webrtc_compatible(current)
        self.store.update(pid,current,expected_config=snapshot)

    def assign_proxy(self,pid,proxy,use_auth=False,*,ip_settings=False,webrtc_mode=None):
        from .proxy_vault import assign_proxy
        return assign_proxy(self,pid,proxy,use_auth,ip_settings=ip_settings,webrtc_mode=webrtc_mode)

    def restore_previous_config(self, pid, expected_revision):
        from .model import validate
        from .proxy_settings import keep_webrtc_compatible
        from .proxy_vault import load_proxy

        self.life.idle(pid)
        with self.store.db as db:
            db.execute('BEGIN IMMEDIATE')
            profile = self.store.get(pid)
            if profile['trashed'] is not None or profile['state'] != 'stopped':
                raise ValueError('Для восстановления настроек нужен остановленный профиль вне корзины.')
            versions = db.execute('SELECT revision,config FROM history WHERE profile_id=? '
                                  'ORDER BY revision DESC LIMIT 2', (pid,)).fetchall()
            if len(versions) != 2 or versions[0]['revision'] != expected_revision:
                raise ValueError('История изменилась. Обновите журнал и проверьте изменения.')
            config = json.loads(versions[1]['config'])
            keep_webrtc_compatible(config)
            config = validate(config)
            if config['proxy'] and config['proxy']['auth'] == 'managed':
                load_proxy(self.store, pid, config['proxy'])
            self.store._write_revision(pid, json.dumps(config, ensure_ascii=False))
        self.store.event('configuration_restored', pid)

    def duplicate(self, pid):
        cfg = json.loads(self.store.get(pid)['config'])
        cfg['name'] = (cfg['name'] + ' — копия')[:120]
        if cfg['proxy'] and cfg['proxy']['auth']=='managed':
            from .proxy_vault import load_proxy
            return self.create_authenticated(cfg,load_proxy(self.store,pid,cfg['proxy']))
        return self.store.create_many([cfg])[0]

    def create_authenticated(self,cfg,proxy):
        from .proxy_vault import encrypt_proxy,secret_path
        from .model import validate
        from uuid import uuid4
        cfg=validate({**cfg,'proxy':{**proxy.public(),'auth':'managed'}})
        pid=str(uuid4())
        path=secret_path(self.store,pid)
        ciphertext=encrypt_proxy(proxy)
        path.parent.mkdir(exist_ok=True)
        atomic_write(path,ciphertext)
        try:
            with self.store.db:
                self.store._insert_profile(pid,cfg)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        self.store.event('created',pid)
        return pid

    def organize(self, ids, *, tag_mode='add', tags=(), folder=None, label=None):
        """Change selected metadata without copying browser sessions."""
        if not ids or len(ids) > 500 or len(set(ids)) != len(ids):
            raise ValueError('Выберите от 1 до 500 разных профилей.')
        if tag_mode not in ('add', 'remove', 'replace'):
            raise ValueError('Неизвестный режим изменения тегов.')
        if not isinstance(tags, (list, tuple)) or any(not isinstance(t, str) for t in tags):
            raise ValueError('Теги должны быть списком строк.')
        tags = list(dict.fromkeys(t.strip() for t in tags if t.strip()))
        if len(tags) > 30 or any(len(t) > 80 for t in tags):
            raise ValueError('Допускается до 30 тегов, до 80 символов каждый.')
        from .model import validate
        changes = []
        for pid in ids:
            self.life.idle(pid)
            row = self.store.get(pid)
            if row['trashed'] is not None:
                raise ValueError('Сначала восстановите профиль из корзины.')
            cfg = json.loads(row['config'])
            before = json.loads(row['config'])
            if tag_mode == 'replace':
                cfg['tags'] = tags[:]
            elif tag_mode == 'remove':
                cfg['tags'] = [t for t in cfg['tags'] if t not in tags]
            else:
                cfg['tags'] = list(dict.fromkeys([*cfg['tags'], *tags]))
            if folder is not None:
                cfg['folder'] = folder
            if label is not None:
                cfg['label'] = label
            cfg = validate(cfg)
            if cfg != before:
                changes.append((pid, cfg))
        self.store.update_many(changes)
        return len(changes)

    def trash(self, pid, restore=False):
        self.trash_many([pid], restore=restore)

    def trash_many(self, ids, restore=False):
        """Move the entire selection together; keep session files intact."""
        if not isinstance(ids, (list, tuple)) or not 1 <= len(ids) <= 500 or len(set(ids)) != len(ids):
            raise ValueError('Выберите от 1 до 500 разных профилей.')
        changed = []
        for pid in ids:
            row = self.store.get(pid)
            if (row['trashed'] is not None) == (not restore):
                continue
            self.life.idle(pid, recovery=True)
            changed.append(pid)
        now = time.time()
        with self.store.db:
            for pid in changed:
                cursor = self.store.db.execute(
                    "UPDATE profiles SET trashed=?,modified=? WHERE id=? AND state<>'purging'",
                    (None if restore else now, now, pid))
                if cursor.rowcount != 1:
                    raise ValueError('Профиль уже удаляется окончательно.')
        for pid in changed:
            self.store.event('untrashed' if restore else 'trashed', pid)
        return changed

    def purge(self, pid):
        """Delete one trashed profile, leaving an explicit retry state on I/O failure."""
        from .observations import path_for
        from .proxy_vault import secret_path

        profile = self.life.idle(pid, recovery=True, purging=True)
        if profile['trashed'] is None:
            raise ValueError('Сначала переместите профиль в корзину.')
        directory = self.store.path(pid)
        if directory.resolve() != directory:
            raise ValueError('Небезопасный каталог профиля.')
        safe_tree(directory)
        secret = secret_path(self.store, pid)
        observation = path_for(self.store, pid)
        with self.store.db:
            cursor = self.store.db.execute(
                "UPDATE profiles SET state='purging' WHERE id=? AND trashed IS NOT NULL "
                "AND state IN ('stopped','recovery','purging')", (pid,))
            if cursor.rowcount != 1:
                raise ValueError('Профиль изменился. Обновите корзину и повторите.')
        try:
            if directory.exists():
                shutil.rmtree(directory)
            secret.unlink(missing_ok=True)
            observation.unlink(missing_ok=True)
        except OSError as error:
            raise ValueError('Удаление прервалось. Закройте программы, использующие файлы профиля, '
                             'и нажмите «Удалить навсегда» ещё раз.') from error
        with self.store.db:
            self.store.db.execute('DELETE FROM history WHERE profile_id=?', (pid,))
            self.store.db.execute("DELETE FROM profiles WHERE id=? AND state='purging'", (pid,))
        self.store.event('purged', pid)

    def export(self, ids, destination):
        configs = []
        for pid in ids:
            cfg = json.loads(self.store.get(pid)['config'])
            cfg['start_pages'] = [urlunsplit((*urlsplit(u)[:3], '', '')) for u in cfg['start_pages']]
            configs.append(cfg)
        atomic_write(destination, json.dumps({'format': 1, 'profiles': configs},
                                            ensure_ascii=False, indent=2).encode())

    def preview_import(self, path):
        from pathlib import Path
        from .model import validate
        path = Path(path)
        if path.stat().st_size > 2*1024*1024:
            raise ValueError('Лимит импорта: 2 МиБ.')
        document = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(document, dict) or set(document) != {'format', 'profiles'} or document['format'] != 1:
            raise ValueError('Ожидается формат Exradrect JSON v1.')
        configs = document['profiles']
        if not isinstance(configs, list) or not 1 <= len(configs) <= 500:
            raise ValueError('Допускается от 1 до 500 профилей.')
        checked = []
        for i, cfg in enumerate(configs):
            try:
                checked.append(validate(cfg))
            except (ValueError,TypeError) as e:
                raise ValueError(f'Строка {i+1}: {e}') from e
        return checked

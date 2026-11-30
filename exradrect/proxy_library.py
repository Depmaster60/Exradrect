"""Independent proxy catalogue. Credentials are encrypted with Windows DPAPI."""
from dataclasses import dataclass, field
from contextlib import nullcontext
import json
import re
import time
from itertools import islice
from urllib.parse import urlsplit
from uuid import uuid4
from .platform_win import protect, unprotect
from .proxy_check import parse_proxy, ProxyInput


MAX_IMPORT_ROWS = 500
IMPORT_LIMIT_ERROR = 'За один раз можно обработать до 500 строк.'


@dataclass(frozen=True)
class ProxyImportRow:
    number: int
    item: tuple[ProxyInput, list[str], str, str] | None = field(default=None, repr=False)
    error: str = ''
    explicit_scheme: bool = False


def parse_tags(tags):
    labels=list(dict.fromkeys(s.strip() for s in tags.split(',') if s.strip()))
    if len(labels)>30 or any(len(s)>80 for s in labels):
        raise ValueError('Допускается до 30 тегов по 80 символов.')
    return labels


def preview_proxy_row(number, line, scheme, labels, username='', password='', explicit_scheme=False):
    note = ''
    rotation = ''
    try:
        match = re.search(r'\{([^{}]*)\}$', line)
        if match:
            note = match[1]
            line = line[:match.start()].strip()
        match = re.search(r'\[(https://[^\[\]]+)\]$', line)
        if match:
            rotation = match[1]
            line = line[:match.start()].strip()
            url = urlsplit(rotation)
            if (not url.hostname or url.username or url.password or len(rotation)>4096
                    or any(ord(c)<32 for c in rotation)):
                raise ValueError()
        if len(note)>2000:
            raise ValueError()
    except ValueError:
        return ProxyImportRow(number, error='Проверьте ссылку смены IP и длину заметки (до 2000 символов).')
    try:
        proxy = parse_proxy(line, scheme, username, password)
    except ValueError as error:
        return ProxyImportRow(number, error=str(error))
    explicit_scheme = explicit_scheme or bool(re.match(r'^[A-Za-z][A-Za-z0-9+.-]*://', line))
    return ProxyImportRow(number, (proxy, labels, note, rotation), explicit_scheme=explicit_scheme)


def preview_proxy_text(text, scheme='socks5', tags=''):
    labels = parse_tags(tags)
    lines = ((number, line) for number, raw in enumerate(text.splitlines(), 1)
             if (line := raw.strip()) and not line.startswith('#'))
    rows = list(islice(lines, MAX_IMPORT_ROWS + 1))
    if len(rows) > MAX_IMPORT_ROWS:
        raise ValueError(IMPORT_LIMIT_ERROR)
    return [preview_proxy_row(number, line, scheme, labels) for number, line in rows]


def parse_import(text, scheme='socks5', tags=''):
    rows = preview_proxy_text(text, scheme, tags)
    if not rows:
        raise ValueError('Введите от 1 до 500 прокси, по одному на строку.')
    for row in rows:
        if row.error:
            raise ValueError(f'Строка {row.number}: {row.error}')
    return [row.item for row in rows]


class ProxyLibrary:
    def __init__(self,store):
        self.store=store; self.db=store.db
        self.db.execute('''CREATE TABLE IF NOT EXISTS proxy_library (
            id INTEGER PRIMARY KEY AUTOINCREMENT, endpoint TEXT NOT NULL,
            secret BLOB NOT NULL, tags TEXT NOT NULL, note TEXT NOT NULL,
            result TEXT NOT NULL DEFAULT '{}', revision INTEGER NOT NULL DEFAULT 1,
            deleted INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, binding TEXT)''')
        if 'binding' not in {row[1] for row in self.db.execute('PRAGMA table_info(proxy_library)')}:
            self.db.execute('ALTER TABLE proxy_library ADD COLUMN binding TEXT')
        self.db.commit()

    def rows(self):
        rows=[]
        for r in self.db.execute('SELECT id,endpoint,tags,note,result,revision,deleted,created '
                                 'FROM proxy_library WHERE deleted=0 ORDER BY id'):
            row=dict(r)
            for key in ('endpoint','tags','result'):row[key]=json.loads(row[key])
            rows.append(row)
        return rows

    def credentials(self,uid):
        data = self._secret(uid)
        return ProxyInput(data['scheme'], data['host'], data['port'], data['username'], data['password'])

    def rotation_url(self, uid):
        return self._secret(uid).get('rotation', '')

    def _secret(self, uid):
        row=self.db.execute('SELECT endpoint,secret,binding FROM proxy_library WHERE id=? AND deleted=0',(int(uid),)).fetchone()
        if row is None:raise ValueError('Прокси уже удалён.')
        try:
            data=json.loads(unprotect(row['secret']))
            endpoint=json.loads(row['endpoint'])
            if any(data[k]!=endpoint[k] for k in ('scheme','host','port')):raise ValueError()
            if not all(isinstance(data[k], str) for k in ('username', 'password')):
                raise ValueError()
            if row['binding'] is None and 'binding' not in data:
                # Upgrade a legacy record after DPAPI and endpoint validation.
                binding = str(uuid4())
                secret = protect(json.dumps({**data, 'binding': binding}).encode())
                with (nullcontext() if self.db.in_transaction else self.db):
                    changed = self.db.execute('UPDATE proxy_library SET secret=?,binding=? WHERE id=? '
                                              'AND binding IS NULL AND secret=?',
                                              (secret,binding,int(uid),row['secret']))
                    if changed.rowcount != 1:
                        raise ValueError()
            elif not row['binding'] or data.get('binding') != row['binding']:
                raise ValueError()
            return data
        except (ValueError,KeyError,RuntimeError,TypeError,AttributeError):
            raise ValueError('Не удалось расшифровать прокси для текущего пользователя Windows.') from None

    def _identities(self, candidates, excluded=None):
        known = set()
        for row in self.db.execute('SELECT id,endpoint FROM proxy_library WHERE deleted=0'):
            if row['id'] == excluded:
                continue
            endpoint = json.loads(row['endpoint'])
            proxy = ProxyInput(endpoint['scheme'], endpoint['host'], endpoint['port'])
            if proxy.identity()[:3] in candidates:
                known.add(self.credentials(row['id']).identity())
        return known

    def add(self,items,deduplicate=True):
        if len(items)>MAX_IMPORT_ROWS:raise ValueError('За один раз можно добавить до 500 прокси.')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            candidates = {proxy.identity()[:3] for proxy, *_ in items}
            known = self._identities(candidates) if deduplicate else set()
            pending = []
            skipped = 0
            for proxy, tags, note, rotation in items:
                key = proxy.identity()
                if deduplicate and key in known:
                    skipped += 1
                    continue
                known.add(key)
                binding = str(uuid4())
                secret = protect(json.dumps(dict(binding=binding, scheme=proxy.scheme, host=proxy.host, port=proxy.port,
                    username=proxy.username, password=proxy.password, rotation=rotation)).encode())
                endpoint = proxy.public()
                endpoint['auth'] = 'managed' if proxy.username else 'none'
                pending.append((json.dumps(endpoint), secret, json.dumps(tags), note, time.time(),binding))
            self.db.executemany('INSERT INTO proxy_library(endpoint,secret,tags,note,created,binding) VALUES(?,?,?,?,?,?)',pending)
        return len(pending),skipped

    def remove(self,ids):
        with self.db:
            self.db.executemany('UPDATE proxy_library SET deleted=1,revision=revision+1 WHERE id=?',[(int(i),) for i in ids])

    def restore(self,ids):
        with self.db:
            self.db.executemany('UPDATE proxy_library SET deleted=0,revision=revision+1 WHERE id=?',[(int(i),) for i in ids])

    def metadata(self,uid,tags,note):
        if len(note)>2000:raise ValueError('Заметка — до 2000 символов.')
        labels=parse_import('localhost:8080',tags=tags)[0][1]
        with self.db:
            self.db.execute('UPDATE proxy_library SET tags=?,note=?,revision=revision+1 WHERE id=? AND deleted=0',
                (json.dumps(labels),note,int(uid)))

    def replace(self,uid,item,expected_revision=None):
        proxy,tags,note,rotation=item
        endpoint=proxy.public();endpoint['auth']='managed' if proxy.username else 'none'
        binding=str(uuid4())
        secret=protect(json.dumps(dict(binding=binding,scheme=proxy.scheme,host=proxy.host,port=proxy.port,
            username=proxy.username,password=proxy.password,rotation=rotation)).encode())
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            current=self.db.execute('SELECT revision FROM proxy_library WHERE id=? AND deleted=0',(uid,)).fetchone()
            if current is None or (expected_revision is not None and current[0]!=expected_revision):
                raise ValueError('Запись изменилась. Откройте актуальные настройки прокси.')
            identity = proxy.identity()
            if identity in self._identities({identity[:3]}, excluded=uid):
                raise ValueError('Такой прокси уже есть в библиотеке.')
            self.db.execute("UPDATE proxy_library SET endpoint=?,secret=?,tags=?,note=?,binding=?,result='{}',revision=revision+1 WHERE id=?",
                (json.dumps(endpoint),secret,json.dumps(tags),note,binding,int(uid)))

    def checked(self,uid,revision,result):
        allowed=('ok','external_ip','elapsed_ms','error_code','stage','country','country_code','region','city','geo_status','proxy',
            'dns','tcp','authentication','tunnel','target_tls','test_service','proxy_tls',
            'proxy_http_status','service_http_status')
        safe={k:result[k] for k in allowed if k in result};safe['checked_at']=result.get('checked_at', time.time())
        with self.db:
            self.db.execute('UPDATE proxy_library SET result=? WHERE id=? AND revision=? AND deleted=0',
                (json.dumps(safe),int(uid),revision))

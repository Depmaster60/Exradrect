"""Single-team metadata server. No browser session files or proxy secrets."""
import hashlib
import json
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from .model import validate, valid_id


class TeamError(Exception):
    def __init__(self, status, code, **details):
        self.status, self.code, self.details = status, code, details
        super().__init__(code)


class TeamStore:
    def __init__(self, path, clock=time.time):
        self.clock = clock
        from .store import private_database
        private_database(path)
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('PRAGMA foreign_keys=ON')
        version = self.db.execute('PRAGMA user_version').fetchone()[0]
        if version > 1:
            raise ValueError('Unsupported team database version')
        if version == 0:
            self.db.executescript('''BEGIN IMMEDIATE;
            CREATE TABLE members(id TEXT PRIMARY KEY, name TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('owner','editor','viewer')), active INTEGER NOT NULL);
            CREATE TABLE tokens(id TEXT PRIMARY KEY, member TEXT NOT NULL REFERENCES members(id),
                digest TEXT UNIQUE NOT NULL, expires REAL NOT NULL, revoked INTEGER NOT NULL);
            CREATE TABLE profiles(id TEXT PRIMARY KEY, version INTEGER NOT NULL,
                config TEXT NOT NULL, checksum TEXT NOT NULL, fence INTEGER NOT NULL DEFAULT 0,
                lease_token TEXT, lease_until REAL NOT NULL DEFAULT 0);
            CREATE TABLE revisions(profile TEXT NOT NULL REFERENCES profiles(id), version INTEGER NOT NULL,
                config TEXT NOT NULL, checksum TEXT NOT NULL, actor TEXT NOT NULL,
                PRIMARY KEY(profile,version));
            CREATE TABLE conflicts(id TEXT PRIMARY KEY, profile TEXT NOT NULL REFERENCES profiles(id),
                base_version INTEGER NOT NULL, current_version INTEGER NOT NULL,
                config TEXT NOT NULL, checksum TEXT NOT NULL, actor TEXT NOT NULL);
            CREATE TABLE audit(id INTEGER PRIMARY KEY, at REAL NOT NULL,
                actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL);
            PRAGMA user_version=1;
            COMMIT;''')

    @contextmanager
    def transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def close(self):
        self.db.close()

    def audit(self, actor, action, target):
        self.db.execute('INSERT INTO audit(at,actor,action,target) VALUES(?,?,?,?)',
                        (self.clock(), actor, action, target))

    def issue(self, member):
        token = secrets.token_urlsafe(32)
        tid = str(uuid.uuid4())
        self.db.execute('INSERT INTO tokens VALUES(?,?,?,?,0)',
                        (tid, member, hashlib.sha256(token.encode()).hexdigest(), self.clock()+86400))
        return {'token': token, 'token_id': tid, 'expires_in': 86400}

    def bootstrap(self, persist=None):
        with self.transaction():
            if self.db.execute('SELECT 1 FROM members').fetchone():
                raise TeamError(409, 'already_initialized')
            mid = str(uuid.uuid4())
            self.db.execute('INSERT INTO members VALUES(?,?,?,1)', (mid, 'Owner', 'owner'))
            result = self.issue(mid)
            self.audit(mid, 'bootstrap', mid)
            if persist:
                persist(result)
            return result

    def authenticate(self, token):
        if not isinstance(token, str) or len(token) > 256:
            raise TeamError(401, 'invalid_token')
        row = self.db.execute('''SELECT members.*,tokens.id AS token_id FROM tokens
            JOIN members ON members.id=tokens.member WHERE tokens.digest=?
            AND revoked=0 AND expires>? AND active=1''',
            (hashlib.sha256(token.encode()).hexdigest(), self.clock())).fetchone()
        if row is None:
            raise TeamError(401, 'invalid_token')
        return dict(row)

    def recover_owner(self, persist=None):
        """Offline administrator operation; never exposed through HTTP."""
        with self.transaction():
            owner = self.db.execute("SELECT id FROM members WHERE role='owner' AND active=1").fetchone()
            if owner is None:
                raise TeamError(404, 'owner_not_found')
            self.db.execute('UPDATE tokens SET revoked=1 WHERE member=?', (owner['id'],))
            result = self.issue(owner['id'])
            self.audit(owner['id'], 'owner_credential_recovered', owner['id'])
            if persist:
                persist(result)
            return result

    @staticmethod
    def require(actor, roles):
        if actor['role'] not in roles:
            raise TeamError(403, 'permission_denied')

    @staticmethod
    def canonical(config):
        config = validate(config)
        # Cloud MVP deliberately excludes proxy configuration and URL credentials/query data.
        from urllib.parse import urlsplit
        if config.get('dns_server') or config.get('blocked_domains'):
            raise TeamError(400,'remove_private_dns_before_upload')
        if config['proxy'] is not None or any(urlsplit(u).query or urlsplit(u).fragment
                                              for u in config['start_pages']):
            raise TeamError(400, 'remove_proxy_and_url_query_before_upload')
        body = json.dumps(config, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        return body, hashlib.sha256(body.encode()).hexdigest()

    def dispatch(self, token, action, data):
        conflict = None
        with self.transaction():
            actor = self.authenticate(token)
            if action == 'members':
                self.require(actor, ('owner',))
                return [dict(r) for r in self.db.execute('SELECT * FROM members')]
            if action == 'set_role':
                self.require(actor, ('owner',))
                mid = valid_id(data['member_id'])
                role = data.get('role')
                if role not in ('editor', 'viewer'):
                    raise TeamError(400, 'invalid_role')
                member = self.db.execute('SELECT * FROM members WHERE id=?', (mid,)).fetchone()
                if member is None:
                    raise TeamError(404, 'member_not_found')
                if member['role'] == 'owner' or not member['active']:
                    raise TeamError(400, 'member_role_locked')
                self.db.execute('UPDATE members SET role=? WHERE id=?', (role, mid))
                if role == 'viewer':
                    self.db.execute('''UPDATE profiles SET lease_token=NULL,lease_until=0
                        WHERE lease_token IN (SELECT id FROM tokens WHERE member=?)''', (mid,))
                self.audit(actor['id'], 'role_changed_'+role, mid)
                return {'member_id':mid, 'role':role}
            if action == 'invite':
                self.require(actor, ('owner',))
                if data.get('role') not in ('editor', 'viewer'):
                    raise TeamError(400, 'invalid_role')
                name = data.get('name')
                if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120:
                    raise TeamError(400, 'invalid_name')
                mid = str(uuid.uuid4())
                self.db.execute('INSERT INTO members VALUES(?,?,?,1)', (mid, name, data['role']))
                result = self.issue(mid)
                self.audit(actor['id'], 'member_created', mid)
                return dict(result, member_id=mid)
            if action == 'revoke':
                self.require(actor, ('owner',))
                mid = valid_id(data['member_id'])
                member = self.db.execute('SELECT role FROM members WHERE id=?', (mid,)).fetchone()
                if member is None:
                    raise TeamError(404, 'member_not_found')
                if member['role'] == 'owner':
                    raise TeamError(400, 'cannot_revoke_owner')
                self.db.execute('UPDATE members SET active=0 WHERE id=?', (mid,))
                self.db.execute('UPDATE tokens SET revoked=1 WHERE member=?', (mid,))
                self.audit(actor['id'], 'member_revoked', mid)
                return {'revoked': True}
            if action == 'list':
                return [dict(r) for r in self.db.execute('SELECT id,version,checksum FROM profiles')]
            if action == 'audit':
                self.require(actor, ('owner',))
                return [dict(r) for r in self.db.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 200')]
            pid = valid_id(data['id'])
            if action == 'create':
                self.require(actor, ('owner', 'editor'))
                body, checksum = self.canonical(data['config'])
                if self.db.execute('SELECT 1 FROM profiles WHERE id=?', (pid,)).fetchone():
                    raise TeamError(409, 'profile_exists')
                self.db.execute('INSERT INTO profiles(id,version,config,checksum) VALUES(?,1,?,?)',
                                (pid, body, checksum))
                self.db.execute('INSERT INTO revisions VALUES(?,1,?,?,?)', (pid, body, checksum, actor['id']))
                self.audit(actor['id'], 'profile_created', pid)
                return {'id': pid, 'version': 1, 'checksum': checksum}
            profile = self.db.execute('SELECT * FROM profiles WHERE id=?', (pid,)).fetchone()
            if profile is None:
                raise TeamError(404, 'profile_not_found')
            if action == 'get':
                return {'id': pid, 'version': profile['version'],
                        'config': json.loads(profile['config']), 'checksum': profile['checksum']}
            if action == 'conflicts':
                return [dict(r) for r in self.db.execute('SELECT * FROM conflicts WHERE profile=?', (pid,))]
            if action == 'history':
                return [dict(r) for r in self.db.execute('''SELECT version,checksum,actor FROM revisions
                    WHERE profile=? ORDER BY version DESC''', (pid,))]
            if action == 'revision':
                if type(data.get('version')) is not int or data['version'] < 1:
                    raise TeamError(400, 'invalid_version')
                row = self.db.execute('SELECT * FROM revisions WHERE profile=? AND version=?',
                                      (pid, data['version'])).fetchone()
                if row is None:
                    raise TeamError(404, 'revision_not_found')
                return {'id':pid, 'version':row['version'], 'checksum':row['checksum'],
                        'config':json.loads(row['config'])}
            self.require(actor, ('owner', 'editor'))
            if action == 'acquire':
                if profile['lease_until'] > self.clock():
                    raise TeamError(409, 'profile_leased')
                fence = profile['fence'] + 1
                self.db.execute('UPDATE profiles SET fence=?,lease_token=?,lease_until=? WHERE id=?',
                                (fence, actor['token_id'], self.clock()+60, pid))
                return {'fence': fence, 'expires_in': 60}
            if (type(data.get('fence')) is not int or data['fence'] != profile['fence'] or
                    profile['lease_token'] != actor['token_id'] or profile['lease_until'] <= self.clock()):
                raise TeamError(409, 'stale_lease')
            if action == 'heartbeat':
                self.db.execute('UPDATE profiles SET lease_until=? WHERE id=?', (self.clock()+60, pid))
                return {'expires_in': 60}
            if action == 'release':
                self.db.execute('UPDATE profiles SET lease_token=NULL,lease_until=0 WHERE id=?', (pid,))
                return {'released': True}
            if action not in ('publish', 'restore'):
                raise TeamError(400, 'unknown_action')
            base = data['base_version']
            if type(base) is not int or base < 1:
                raise TeamError(400, 'invalid_version')
            if action == 'restore':
                if data.get('source') == 'revision':
                    if type(data.get('source_id')) is not int or data['source_id'] < 1:
                        raise TeamError(400, 'invalid_version')
                    source = self.db.execute('SELECT config,checksum FROM revisions WHERE profile=? AND version=?',
                                             (pid, data['source_id'])).fetchone()
                elif data.get('source') == 'conflict':
                    source = self.db.execute('SELECT config,checksum FROM conflicts WHERE profile=? AND id=?',
                                             (pid, valid_id(data['source_id']))).fetchone()
                else:
                    raise TeamError(400, 'invalid_restore_source')
                if source is None:
                    raise TeamError(404, 'restore_source_not_found')
                body, checksum = self.canonical(json.loads(source['config']))
                if checksum != source['checksum']:
                    raise TeamError(409, 'source_integrity_error')
            else:
                body, checksum = self.canonical(data['config'])
            if base != profile['version']:
                cid = str(uuid.uuid4())
                self.db.execute('INSERT INTO conflicts VALUES(?,?,?,?,?,?,?)',
                                (cid, pid, base, profile['version'], body, checksum, actor['id']))
                self.audit(actor['id'], 'conflict_preserved', pid)
                conflict = TeamError(409, 'version_conflict', conflict_id=cid, current_version=profile['version'])
            else:
                version = profile['version'] + 1
                self.db.execute('INSERT INTO revisions VALUES(?,?,?,?,?)', (pid, version, body, checksum, actor['id']))
                self.db.execute('UPDATE profiles SET version=?,config=?,checksum=? WHERE id=?',
                                (version, body, checksum, pid))
                self.audit(actor['id'], 'profile_restored' if action == 'restore' else 'profile_published', pid)
                return {'id': pid, 'version': version, 'checksum': checksum}
        # Commit the alternative version before returning HTTP 409.
        raise conflict

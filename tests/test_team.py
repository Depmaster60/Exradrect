import io
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from exradrect.team_store import TeamStore, TeamError
from exradrect.team_server import Handler
from exradrect.team_client import TeamClient
from exradrect.store import Store


class TeamTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.now = 1000
        self.path = Path(self.tmp.name)/'team.sqlite'
        self.s = TeamStore(self.path, clock=lambda:self.now)
        self.owner = self.s.bootstrap()['token']
        self.editor = self.call(self.owner, 'invite', name='Editor', role='editor')
        self.viewer = self.call(self.owner, 'invite', name='Viewer', role='viewer')
        self.pid = str(uuid.uuid4())
        self.call(self.owner, 'create', id=self.pid, config={'name':'Original'})

    def tearDown(self):
        self.s.close()
        self.tmp.cleanup()

    def call(self, token, action, **data):
        return self.s.dispatch(token, action, data)

    def fails(self, code, token, action, **data):
        with self.assertRaises(TeamError) as ctx:
            self.call(token, action, **data)
        self.assertEqual(ctx.exception.code, code)

    def test_permissions_and_revocation(self):
        token = self.viewer['token']
        self.assertEqual(self.call(token, 'get', id=self.pid)['version'], 1)
        self.fails('permission_denied', token, 'acquire', id=self.pid)
        self.fails('permission_denied', self.editor['token'], 'invite', name='X', role='editor')
        self.call(self.owner, 'revoke', member_id=self.viewer['member_id'])
        self.fails('invalid_token', token, 'list')
        self.fails('invalid_token', 'invalid', 'list')

    def test_role_change_invalidates_editor_lease_immediately(self):
        token = self.editor['token']
        fence = self.call(token, 'acquire', id=self.pid)['fence']
        self.call(self.owner, 'set_role', member_id=self.editor['member_id'], role='viewer')
        self.fails('permission_denied', token, 'publish', id=self.pid, fence=fence,
                   base_version=1, config={'name':'Blocked'})
        new = self.call(self.owner, 'acquire', id=self.pid)['fence']
        self.assertGreater(new, fence)
        self.fails('permission_denied', token, 'set_role', member_id=self.editor['member_id'],role='editor')

    def test_restore_revision_preserves_history(self):
        f = self.call(self.owner, 'acquire', id=self.pid)['fence']
        self.call(self.owner, 'publish', id=self.pid, fence=f, base_version=1,config={'name':'Latest'})
        result = self.call(self.owner, 'restore',id=self.pid,fence=f,base_version=2,source='revision',source_id=1)
        self.assertEqual(result['version'],3)
        self.assertEqual(self.call(self.owner,'get',id=self.pid)['config']['name'],'Original')
        self.assertEqual(self.call(self.viewer['token'],'revision',id=self.pid,version=2)['config']['name'],'Latest')
        self.assertEqual(len(self.call(self.owner,'history',id=self.pid)),3)
        self.fails('permission_denied',self.viewer['token'],'restore',id=self.pid,fence=f,
                   base_version=3,source='revision',source_id=2)

    def test_restore_conflict_and_reject_cross_profile_source(self):
        f = self.call(self.owner,'acquire',id=self.pid)['fence']
        self.call(self.owner,'publish',id=self.pid,fence=f,base_version=1,config={'name':'Latest'})
        self.fails('version_conflict',self.owner,'publish',id=self.pid,fence=f,base_version=1,config={'name':'Alternative'})
        cid = self.call(self.owner,'conflicts',id=self.pid)[0]['id']
        other = str(uuid.uuid4())
        self.call(self.owner,'create',id=other,config={'name':'Other'})
        f2 = self.call(self.owner,'acquire',id=other)['fence']
        self.fails('restore_source_not_found',self.owner,'restore',id=other,fence=f2,
                   base_version=1,source='conflict',source_id=cid)
        self.call(self.owner,'restore',id=self.pid,fence=f,base_version=2,source='conflict',source_id=cid)
        self.assertEqual(self.call(self.owner,'get',id=self.pid)['config']['name'],'Alternative')
        self.assertEqual(len(self.call(self.owner,'conflicts',id=self.pid)),1)

    def test_stale_restore_does_not_overwrite_and_corruption_is_rejected(self):
        f = self.call(self.owner,'acquire',id=self.pid)['fence']
        self.call(self.owner,'publish',id=self.pid,fence=f,base_version=1,config={'name':'Latest'})
        self.fails('version_conflict',self.owner,'restore',id=self.pid,fence=f,base_version=1,source='revision',source_id=1)
        self.assertEqual(self.call(self.owner,'get',id=self.pid)['config']['name'],'Latest')
        self.s.db.execute('UPDATE revisions SET checksum=? WHERE profile=? AND version=1',('bad',self.pid))
        self.fails('source_integrity_error',self.owner,'restore',id=self.pid,fence=f,base_version=2,source='revision',source_id=1)

    def test_owner_role_and_revoked_members_cannot_be_changed(self):
        owner_id = self.s.authenticate(self.owner)['id']
        self.fails('member_role_locked',self.owner,'set_role',member_id=owner_id,role='viewer')
        self.call(self.owner,'revoke',member_id=self.editor['member_id'])
        self.fails('member_role_locked',self.owner,'set_role',member_id=self.editor['member_id'],role='editor')

    def test_expiration_and_bootstrap(self):
        self.now += 86401
        self.fails('invalid_token', self.owner, 'list')
        with self.assertRaises(TeamError):
            self.s.bootstrap()
        fresh = self.s.recover_owner()['token']
        self.assertEqual(len(self.call(fresh, 'list')), 1)
        self.fails('invalid_token', self.owner, 'list')

    def test_fencing_after_lease_expires(self):
        a = self.call(self.owner, 'acquire', id=self.pid)['fence']
        self.fails('profile_leased', self.editor['token'], 'acquire', id=self.pid)
        self.now += 61
        b = self.call(self.editor['token'], 'acquire', id=self.pid)['fence']
        self.assertGreater(b, a)
        self.fails('stale_lease', self.owner, 'publish', id=self.pid, fence=a,
                   base_version=1, config={'name':'Stale'})
        self.assertEqual(self.call(self.owner, 'get', id=self.pid)['config']['name'], 'Original')

    def test_conflict_preserved_without_overwriting(self):
        f = self.call(self.owner, 'acquire', id=self.pid)['fence']
        self.call(self.owner, 'publish', id=self.pid, fence=f, base_version=1, config={'name':'Latest'})
        self.fails('version_conflict', self.owner, 'publish', id=self.pid,
                   fence=f, base_version=1, config={'name':'Alternative'})
        self.assertEqual(self.call(self.owner, 'get', id=self.pid)['config']['name'], 'Latest')
        conflicts = self.call(self.owner, 'conflicts', id=self.pid)
        self.assertEqual(json.loads(conflicts[0]['config'])['name'], 'Alternative')
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM revisions').fetchone()[0], 2)

    def test_heartbeat_release_and_invalid_publish(self):
        f = self.call(self.owner, 'acquire', id=self.pid)['fence']
        self.now += 55
        self.call(self.owner, 'heartbeat', id=self.pid, fence=f)
        self.now += 10
        self.fails('remove_proxy_and_url_query_before_upload', self.owner, 'publish',
                   id=self.pid, fence=f, base_version=1,
                   config={'start_pages':['https://example.com/?secret=value']})
        self.call(self.owner, 'release', id=self.pid, fence=f)
        self.fails('stale_lease', self.owner, 'publish', id=self.pid, fence=f,
                   base_version=1, config={'name':'No lease'})

    def test_revoked_lease_holder_cannot_write(self):
        token = self.editor['token']
        f = self.call(token, 'acquire', id=self.pid)['fence']
        self.call(self.owner, 'revoke', member_id=self.editor['member_id'])
        self.fails('invalid_token', token, 'publish', id=self.pid, fence=f,
                   base_version=1, config={'name':'Revoked'})

    def test_atomic_validation_and_no_plain_tokens(self):
        self.assertNotIn(self.owner, '\n'.join(self.s.db.iterdump()))
        f = self.call(self.owner, 'acquire', id=self.pid)['fence']
        with self.assertRaises(ValueError):
            self.call(self.owner, 'publish', id=self.pid, fence=f,
                      base_version=1, config={'environment':{'canvas':'fake'}})
        self.assertEqual(self.call(self.owner, 'get', id=self.pid)['version'], 1)
        audit = json.dumps(self.call(self.owner, 'audit'))
        self.assertNotIn('Original', audit)
        self.assertNotIn(self.editor['token'], audit)

    def test_restart_persistence(self):
        self.s.close()
        self.s = TeamStore(self.path, clock=lambda:self.now)
        self.assertEqual(self.call(self.owner, 'get', id=self.pid)['config']['name'], 'Original')

    def test_client_download_creates_new_profile_and_checks_hash(self):
        client = TeamClient('http://127.0.0.1:18744', self.owner)
        client.call = lambda action, **data:self.call(self.owner, action, **data)
        local = Store(Path(self.tmp.name)/'local')
        try:
            a = client.download_new(self.pid, local)
            b = client.download_new(self.pid, local)
            self.assertEqual(len({a,b,self.pid}), 3)
            self.assertFalse(local.path(a).exists())
            result = self.call(self.owner, 'get', id=self.pid)
            result['checksum'] = 'wrong'
            client.call = lambda *a, **kw:result
            with self.assertRaises(ValueError):
                client.download_new(self.pid, local)
            self.assertEqual(len(local.list()), 2)
        finally:
            local.close()

    def test_two_database_connections_share_exclusive_lease(self):
        other = TeamStore(self.path, clock=lambda:self.now)
        try:
            self.call(self.owner, 'acquire', id=self.pid)
            with self.assertRaises(TeamError) as ctx:
                other.dispatch(self.editor['token'], 'acquire', {'id':self.pid})
            self.assertEqual(ctx.exception.code, 'profile_leased')
        finally:
            other.close()


class HttpProtocolTests(unittest.TestCase):
    def test_handler_authenticated_roundtrip_without_tcp(self):
        class Socket:
            def __init__(self, raw): self.raw, self.output = raw, b''
            def makefile(self, *args): return io.BytesIO(self.raw)
            def settimeout(self, value): pass
            def sendall(self, data): self.output += data
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            database = Path(tmp)/'team.sqlite'
            store = TeamStore(database)
            owner = store.bootstrap()['token']
            store.close()
            def request(action, token, data):
                body = json.dumps(data).encode()
                raw = (f'POST /v1/{action} HTTP/1.1\r\nHost: 127.0.0.1:18744\r\n'
                       f'Authorization: Bearer {token}\r\nContent-Type: application/json\r\n'
                       f'Content-Length: {len(body)}\r\n\r\n').encode()+body
                sock = Socket(raw)
                Handler(sock, ('127.0.0.1', 1), SimpleNamespace(server_port=18744, database=database))
                header, body = sock.output.split(b'\r\n\r\n', 1)
                return int(header.split(b' ')[1]), json.loads(body)
            pid = str(uuid.uuid4())
            code, result = request('create', owner, {'id':pid, 'config':{'name':'HTTP profile'}})
            self.assertEqual(code, 200)
            code, result = request('get', owner, {'id':pid})
            self.assertEqual(result['result']['config']['name'], 'HTTP profile')
            code, invite = request('invite', owner, {'name':'HTTP viewer', 'role':'viewer'})
            token = invite['result']['token']
            code, _ = request('acquire', token, {'id':pid})
            self.assertEqual(code, 403)
            request('revoke', owner, {'member_id':invite['result']['member_id']})
            code, _ = request('list', token, {})
            self.assertEqual(code, 401)

    def test_handler_rejects_web_origin_and_missing_token(self):
        class Socket:
            def __init__(self, raw):
                self.raw, self.output = raw, b''
            def makefile(self, *args): return io.BytesIO(self.raw)
            def settimeout(self, value): pass
            def sendall(self, data): self.output += data
        for headers, status in [('', b'401'), ('Origin: https://example.com\r\n', b'400')]:
            raw = ('POST /v1/list HTTP/1.1\r\nHost: 127.0.0.1:18744\r\n'
                   'Content-Type: application/json\r\nContent-Length: 2\r\n'+headers+'\r\n{}').encode()
            sock = Socket(raw)
            Handler(sock, ('127.0.0.1', 1), SimpleNamespace(server_port=18744))
            self.assertIn(status, sock.output.split(b'\r\n')[0])


if __name__ == '__main__':
    unittest.main()

"""Real TCP acceptance test, separate from deterministic storage/protocol tests."""
import tempfile
import threading
import uuid
from pathlib import Path
from exradrect.team_store import TeamStore, TeamError
from exradrect.team_server import make_server
from exradrect.team_client import TeamClient


def main():
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
        database = Path(tmp)/'team.sqlite'
        store = TeamStore(database)
        owner = store.bootstrap()['token']
        store.close()
        with make_server(database, 0) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                endpoint = f'http://127.0.0.1:{server.server_port}'
                first = TeamClient(endpoint, owner)
                invite = first.call('invite', name='Network viewer', role='viewer')
                second = TeamClient(endpoint, invite['token'])
                pid = str(uuid.uuid4())
                first.call('create', id=pid, config={'name':'Network profile'})
                assert second.call('get', id=pid)['config']['name'] == 'Network profile'
                first.call('revoke', member_id=invite['member_id'])
                try:
                    second.call('list')
                except TeamError as exc:
                    assert exc.status == 401
                else:
                    raise AssertionError('Revoked token accepted')
                print('PASS: real HTTP two-client transfer and token revocation')
            finally:
                server.shutdown()
                worker.join(timeout=3)


if __name__ == '__main__':
    main()

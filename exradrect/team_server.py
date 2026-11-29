"""Loopback-only development server. Not a public Internet deployment."""
import argparse
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from .team_store import TeamError, TeamStore

MAX_BODY = 256 * 1024
ACTIONS = {'members', 'invite', 'revoke', 'list', 'audit', 'create', 'get',
           'conflicts', 'acquire', 'heartbeat', 'release', 'publish',
           'history', 'revision', 'restore', 'set_role'}


class Handler(BaseHTTPRequestHandler):
    server_version = 'ExradrectTeam/0.3'

    def log_message(self, *args):
        pass  # Never record bearer tokens or request bodies.

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def reply(self, status, body):
        payload = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        store = None
        try:
            expected = f'127.0.0.1:{self.server.server_port}'
            if (self.headers.get_all('Host') != [expected] or self.headers.get('Origin')
                    or self.headers.get('Transfer-Encoding')):
                raise TeamError(400, 'invalid_request_origin')
            if self.headers.get_content_type() != 'application/json':
                raise TeamError(415, 'json_required')
            lengths = self.headers.get_all('Content-Length', [])
            if len(lengths) != 1:
                raise TeamError(411, 'content_length_required')
            length = int(lengths[0])
            if not 0 < length <= MAX_BODY:
                raise TeamError(413, 'body_too_large')
            auth = self.headers.get_all('Authorization', [])
            if len(auth) != 1 or not auth[0].startswith('Bearer '):
                raise TeamError(401, 'token_required')
            if self.path not in {'/v1/'+a for a in ACTIONS}:
                raise TeamError(404, 'route_not_found')
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise TeamError(400, 'incomplete_body')
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise TeamError(400, 'object_required')
            store = TeamStore(self.server.database)
            result = store.dispatch(auth[0][7:], self.path[4:], data)
            self.reply(200, {'result': result})
        except TeamError as exc:
            self.reply(exc.status, {'error': exc.code, **exc.details})
        except (ValueError, KeyError, TypeError, UnicodeError):
            self.reply(400, {'error': 'invalid_request'})
        except (TimeoutError, socket.timeout):
            self.close_connection = True
        except Exception:
            self.reply(500, {'error': 'internal_error'})
        finally:
            if store:
                store.close()


def make_server(database, port=18744):
    server = HTTPServer(('127.0.0.1', port), Handler)
    server.database = str(database)
    return server


class ManagedServer:
    """Loopback service owned and stopped by the desktop manager."""
    def __init__(self,database,port=18744):
        self.server=make_server(database,port)
        self.thread=None

    def start(self):
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.1},daemon=True,name='local-team')
        self.thread.start()

    def close(self):
        if self.thread and self.thread.is_alive():
            self.server.shutdown()
            self.thread.join()
        self.server.server_close()


def main():
    parser = argparse.ArgumentParser(description='Exradrect team configuration server (local preview)')
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--port', type=int, default=18744)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--bootstrap-token-file', type=Path)
    group.add_argument('--recover-owner-token-file', type=Path)
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    database = args.data/'team.sqlite'
    store = TeamStore(database)
    try:
        credential = args.bootstrap_token_file or args.recover_owner_token_file
        if credential:
            from .credentials import save_credential
            persist = lambda result: save_credential(credential, result)
            if args.bootstrap_token_file:
                store.bootstrap(persist=persist)
            else:
                store.recover_owner(persist=persist)
            print('Owner credential created; expires in 24 hours.')
    finally:
        store.close()
    with make_server(database, args.port) as server:
        print(f'Configuration server: http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()

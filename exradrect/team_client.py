"""Explicit config transfer; downloading never replaces a local browser profile."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from .team_store import TeamError, TeamStore


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class TeamClient:
    def __init__(self, endpoint, token):
        url = urlsplit(endpoint)
        if (url.scheme != 'http' or url.hostname != '127.0.0.1' or not url.port or
                url.path not in ('', '/') or url.query or url.fragment or url.username or url.password):
            raise ValueError('Local preview requires http://127.0.0.1:PORT')
        self.endpoint = endpoint.rstrip('/')
        self.token = token
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    @classmethod
    def from_file(cls, endpoint, file):
        from .platform_win import unprotect
        payload = json.loads(unprotect(Path(file).read_bytes()))
        return cls(endpoint, payload['token'])

    def call(self, action, **data):
        from .team_server import ACTIONS
        if action not in ACTIONS:
            raise ValueError('Unknown action')
        if action in ('create', 'publish'):
            # Reject private route and URL settings before constructing an HTTP request.
            body, _ = TeamStore.canonical(data.get('config'))
            data['config'] = json.loads(body)
        req = Request(self.endpoint+'/v1/'+action, json.dumps(data).encode(),
                      {'Authorization': 'Bearer '+self.token, 'Content-Type': 'application/json'}, method='POST')
        try:
            with self.opener.open(req, timeout=8) as response:
                payload = response.read(2*1024*1024+1)
                if len(payload) > 2*1024*1024:
                    raise ValueError('Response too large')
                result = json.loads(payload)['result']
                if action in ('get', 'revision'):
                    if result.get('id') != data.get('id'):
                        raise ValueError('Ответ командного сервера относится к другому профилю.')
                    TeamStore.canonical(result.get('config'))
                return result
        except HTTPError as exc:
            payload = json.loads(exc.read(256*1024))
            raise TeamError(exc.code, payload.get('error', 'server_error'),
                            **{k:v for k,v in payload.items() if k != 'error'}) from None

    def download_new(self, remote_id, local_store):
        result = self.call('get', id=remote_id)
        body = json.dumps(result['config'], ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        if hashlib.sha256(body.encode()).hexdigest() != result['checksum']:
            raise ValueError('Configuration checksum mismatch')
        # New UUID, no session files, no overwriting local changes.
        return local_store.create_many([result['config']])[0]


def main():
    parser = argparse.ArgumentParser(description='Exradrect local team client')
    parser.add_argument('--endpoint', default='http://127.0.0.1:18744')
    parser.add_argument('--token-file', type=Path, required=True)
    parser.add_argument('action', choices=['list', 'members', 'audit', 'invite', 'revoke'])
    parser.add_argument('--name')
    parser.add_argument('--role', choices=['editor', 'viewer'])
    parser.add_argument('--member-id')
    parser.add_argument('--output-token-file', type=Path)
    args = parser.parse_args()
    client = TeamClient.from_file(args.endpoint, args.token_file)
    if args.action == 'invite':
        if not args.name or not args.role or not args.output_token_file:
            parser.error('invite requires --name, --role and --output-token-file')
        from .credentials import invite_to_file
        result = invite_to_file(client, args.output_token_file, args.name, args.role)
        print(json.dumps(result))
    else:
        print(json.dumps(client.call(args.action, member_id=args.member_id), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

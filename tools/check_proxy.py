"""Interactive diagnostic: credentials stay off the command line and disk."""
import argparse
import getpass
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from exradrect.proxy_check import parse_proxy, check_proxy


def main():
    parser=argparse.ArgumentParser(description='HTTP/SOCKS5 authentication and HTTPS exit-IP diagnostic')
    parser.add_argument('--scheme',choices=('http','socks5'),default='http')
    parser.add_argument('--host',required=True)
    parser.add_argument('--port',required=True,type=int)
    args=parser.parse_args()
    user=input('Login (empty for no authentication): ')
    password=getpass.getpass('Password: ') if user else ''
    try:
        host='['+args.host+']' if ':' in args.host else args.host
        proxy=parse_proxy(f'{host}:{args.port}',args.scheme,user,password)
        report=check_proxy(proxy)
    except ValueError as error:
        print(str(error)); return 2
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report['ok'] else 1


if __name__=='__main__': raise SystemExit(main())

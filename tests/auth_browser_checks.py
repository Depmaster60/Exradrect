"""Real compiled-browser routing through a local authenticated upstream fixture."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import socketserver
import json
import time
from exradrect.archives import atomic_write
from exradrect.proxy_check import ProxyInput
from exradrect.proxy_relay import AuthProxyRelay
from exradrect.model import browser_arguments
from tests.test_proxy_auth import AuthRelayTests,fixture_certificate
from contextlib import ExitStack
from unittest.mock import patch
import os
import shutil


def main():
    default_core = Path(__file__).resolve().parents[2]/'ExradrectBuild'/'chromium'/'src'/'out'/'Exradrect'/'chrome.exe'
    parser=argparse.ArgumentParser();parser.add_argument('--browser',default=str(default_core))
    parser.add_argument('--report',type=Path,default=Path('outputs/proxy-routing-latest.json'));args=parser.parse_args()
    report={'time':time.time(),'status':'blocked','cases':[],
            'scope':'actual Chromium, local authenticated HTTP, HTTPS, SOCKS4a and SOCKS5 upstreams; no external proxy, DNS/IPv6/WebRTC leak acceptance'}
    fixture=AuthRelayTests();fixture.setUp();relay=None
    resources=ExitStack()
    try:
        class Origin(socketserver.BaseRequestHandler):
            def handle(self):
                request=self.request.recv(8192);fixture.origin_hits.append(request)
                body=b'<html><body>AUTH-BROWSER-OK</body></html>'
                self.request.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: '+str(len(body)).encode()+b'\r\nConnection: close\r\n\r\n'+body)
        fixture.origin=fixture.server(Origin)
        temp=resources.enter_context(tempfile.TemporaryDirectory())
        cert,tls=fixture_certificate(temp,shutil.which('pwsh') or 'pwsh')
        resources.enter_context(patch.dict(os.environ,SSL_CERT_FILE=str(cert)))
        for scheme in ('http','https','socks4','socks5'):
            host='localhost' if scheme=='https' else '127.0.0.1'
            fixture.origin_hits.clear();fixture.destinations.clear()
            upstream=fixture.upstream('http',tls) if scheme=='https' else fixture.upstream(scheme)
            relay=AuthProxyRelay(ProxyInput(scheme,host,upstream.server_address[1],'account','' if scheme=='socks4' else 'TEST-PASSWORD'))
            with tempfile.TemporaryDirectory(dir=Path.cwd(),prefix='auth-browser-',ignore_cleanup_errors=True) as temp:
                cfg={'proxy':{'scheme':scheme,'host':host,'port':upstream.server_address[1],'auth':'managed'},
                     'start_pages':['http://target.invalid:'+str(fixture.origin.server_address[1])+'/']}
                command=[args.browser,'--headless=new','--dump-dom',*browser_arguments(temp,cfg,relay.endpoint)]
                result=subprocess.run(command,capture_output=True,timeout=30)
                if result.returncode:raise RuntimeError('Browser exit '+str(result.returncode))
                if not (b'AUTH-BROWSER-OK' in result.stdout and fixture.origin_hits):
                    raise RuntimeError('Browser did not reach authenticated '+scheme+' fixture')
                requested=any((b'target.invalid' in d if isinstance(d,bytes) else d[0]==b'target.invalid') for d in fixture.destinations)
                if not requested:raise RuntimeError('Target hostname did not reach upstream '+scheme)
                if any(b'TEST-PASSWORD' in request or b'Proxy-Authorization:' in request for request in fixture.origin_hits):
                    raise RuntimeError('Proxy credentials reached destination')
                report['cases'].append({'scheme':scheme,'status':'pass','target_hostname_forwarded':True,'proxy_credentials_at_origin':False})
                print('PASS: actual Chromium reached destination through authenticated '+scheme+' upstream')
            relay.close();relay=None
            fixture.origin_hits.clear()
            relay = AuthProxyRelay(ProxyInput(scheme, host, upstream.server_address[1],
                                             'wrong' if scheme=='socks4' else 'account', '' if scheme=='socks4' else 'wrong-fixture-password'))
            with tempfile.TemporaryDirectory(prefix='auth-browser-failure-', ignore_cleanup_errors=True) as temp:
                cfg['start_pages'] = [f'http://127.0.0.1:{fixture.origin.server_address[1]}/']
                command = [args.browser, '--headless=new', '--dump-dom',
                           *browser_arguments(temp, cfg, relay.endpoint)]
                result = subprocess.run(command, capture_output=True, timeout=30)
                if fixture.origin_hits or b'AUTH-BROWSER-OK' in result.stdout:
                    raise RuntimeError('Browser reached the origin after rejected '+scheme+' credentials')
                expected_error = 'proxy_auth_required_or_rejected' if scheme in ('http','https') else 'socks4_request_rejected' if scheme=='socks4' else 'socks_credentials_rejected'
                if relay.last_error_code != expected_error:
                    raise RuntimeError('Upstream authentication rejection was not observed for '+scheme+
                                       ': '+str(relay.last_error_code))
            report['cases'].append({'scheme': scheme, 'status': 'pass', 'case': 'rejected_credentials',
                                    'direct_fallback': False})
            print('PASS: rejected '+scheme+' credentials did not reach the origin')
            relay.close();relay=None
            fixture.origin_hits.clear()
            plain=fixture.upstream('http',tls,False) if scheme=='https' else fixture.upstream(scheme,require_auth=False)
            proxy=ProxyInput(scheme,host,plain.server_address[1])
            if scheme in ('https','socks4'):relay=AuthProxyRelay(proxy)
            cfg={'proxy':proxy.public(),'start_pages':[f'http://target.invalid:{fixture.origin.server_address[1]}/']}
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
                args_list=browser_arguments(temp,cfg,relay.endpoint if relay else None)
                result=subprocess.run([args.browser,'--headless=new','--dump-dom',*args_list],capture_output=True,timeout=30)
                if result.returncode or b'AUTH-BROWSER-OK' not in result.stdout or not fixture.origin_hits:
                    raise RuntimeError('Unauthenticated browser route failed for '+scheme)
            if relay:relay.close();relay=None
            report['cases'].append({'scheme':scheme,'status':'pass','case':'no_credentials'})
        report['status']='pass'
    except (OSError,RuntimeError,subprocess.TimeoutExpired) as error:
        report['error']=str(error)
    finally:
        if relay:relay.close()
        fixture.tearDown()
        resources.close()
        args.report.parent.mkdir(parents=True,exist_ok=True)
        atomic_write(args.report,json.dumps(report,indent=2).encode())
    print(json.dumps(report,indent=2))
    if report['status']!='pass':raise SystemExit(1)


if __name__=='__main__':main()

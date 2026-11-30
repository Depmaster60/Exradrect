"""Browser storage and proxy failure checks on a loopback-only fixture."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from http.cookies import SimpleCookie
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import time
from urllib.parse import urlsplit, parse_qs
from exradrect.platform_win import discover_browser
from exradrect.model import browser_arguments, validate
from exradrect.environment_runtime import launch_environment
from tools.verify_contexts import stop_controller

hits=[]
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        hits.append(self.path)
        path=urlsplit(self.path)
        if path.path=='/worker.js':
            body=b"self.addEventListener('activate', event => event.waitUntil(self.clients.claim()))"
            self.send_response(200);self.send_header('Content-Type','application/javascript')
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        if path.path=='/whoami':
            cookies=SimpleCookie(self.headers.get('Cookie',''))
            body=(cookies['session'].value if 'session' in cookies else '').encode()
            self.send_response(200);self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        query=parse_qs(path.query)
        marker=query.get('set',[''])[0]
        if marker and not re.fullmatch(r'profile-[0-9]+',marker):self.send_error(400);return
        script='''async function run(){
        const marker=MARKER;
        const db=await new Promise((resolve,reject)=>{let r=indexedDB.open('test',1);r.onupgradeneeded=()=>r.result.createObjectStore('s');r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)});
        if(marker){localStorage.setItem('m',marker);document.cookie='m='+marker+'; Max-Age=3600; Path=/';await new Promise(r=>{let t=db.transaction('s','readwrite');t.objectStore('s').put(marker,'m');t.oncomplete=r});let c=await caches.open('test');await c.put('/m',new Response(marker))}
        let idb=await new Promise(r=>{let q=db.transaction('s').objectStore('s').get('m');q.onsuccess=()=>r(q.result||null)});
        let c=await caches.open('test'),v=await c.match('/m');
        if(marker){await navigator.serviceWorker.register('/worker.js?owner='+marker);await navigator.serviceWorker.ready}
        const reg=await navigator.serviceWorker.getRegistration(),worker=reg?.active?.scriptURL;
        const identity=await (await fetch('/whoami',{cache:'no-store'})).text();
        document.body.textContent='RESULT:'+JSON.stringify({identity,worker:worker?new URL(worker).searchParams.get('owner'):null,local:localStorage.getItem('m'),cookie:document.cookie,idb,cache:v?await v.text():null,node:typeof process,require:typeof require,userAgent:navigator.userAgent,product:navigator.product});db.close()};run();'''.replace('MARKER',json.dumps(marker))
        body=('<html><body>pending<script>'+script+'</script></body></html>').encode()
        self.send_response(200)
        if marker:self.send_header('Set-Cookie','session='+marker+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=3600')
        self.send_header('Content-Type','text/html');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)


def read_result(controller, url):
    session = controller.open_page(url)['sessionId']
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        reply = controller.protocol.call('Runtime.evaluate', {
            'expression': "document.body?.textContent",
            'returnByValue': True,
        }, session)
        text = reply.get('result', {}).get('value') or ''
        if text.startswith('RESULT:'):
            return json.loads(text.removeprefix('RESULT:'))
        time.sleep(0.1)
    raise RuntimeError('Local storage fixture did not return a result')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', type=Path)
    parser.add_argument('--profiles', type=int, default=2)
    options = parser.parse_args()
    if not 2 <= options.profiles <= 100:
        parser.error('--profiles must be between 2 and 100')
    browser = str(options.browser.resolve(strict=True)) if options.browser else discover_browser()
    hits.clear()
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{server.server_port}/'
        try:
            with tempfile.TemporaryDirectory(prefix='exradrect-browser-test-') as temporary:
                verify_profiles(browser, Path(temporary), base, options.profiles)
        finally:
            server.shutdown()


def verify_profiles(browser, folder, base, count):
    def launch(profile, proxy=None):
        config = validate({'start_pages': [base], 'proxy': proxy})
        arguments = browser_arguments(folder / profile, config)[:-1]
        return launch_environment(browser, arguments, [], {}, transport='loopback',
                                  extra_args=['--headless=new', '--disable-background-networking'])

    def check_profile(index):
        marker = f'profile-{index}'
        expected = (marker, marker, marker, 'm=' + marker)
        controller = launch(marker)
        try:
            empty = read_result(controller, base)
            assert tuple(empty[key] for key in ('local', 'idb', 'cache', 'cookie')) == (None, None, None, ''), index
            assert (empty['identity'],empty['worker'])==('',None), index
            saved = read_result(controller, base + '?set=' + marker)
            assert tuple(saved[key] for key in ('local', 'idb', 'cache', 'cookie')) == expected, index
            assert (saved['identity'],saved['worker'])==(marker,marker), index
            assert saved['node'] == saved['require'] == 'undefined', index
        finally:
            stop_controller(controller, [])
        if index <= min(10, count):
            controller = launch(marker)
            try:
                reopened = read_result(controller, base)
                assert (reopened['identity'],reopened['worker'])==(marker,marker), index
                assert tuple(reopened[key] for key in ('local', 'idb', 'cache', 'cookie')) == expected, index
            finally:
                stop_controller(controller, [])
        return saved['userAgent'], saved['product']

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = executor.map(check_profile, range(1, count + 1))
        for completed, (user_agent, product) in enumerate(results, 1):
            if completed == 1:
                print(f'Browser baseline: {user_agent}; navigator.product={product}', flush=True)
            if completed == count or completed % 10 == 0:
                print(f'PASS: {completed}/{count} isolated profiles', flush=True)
    print(f'PASS: {min(10, count)} profiles retained only their own cookies, HttpOnly sessions, service workers and storage after restart', flush=True)

    before = len(hits)
    proxy = {'scheme': 'http', 'host': '127.0.0.1', 'port': 1, 'auth': 'none'}
    controller = launch('proxy', proxy)
    try:
        try:
            controller.open_page(base)
        except RuntimeError as error:
            if 'net::ERR_PROXY_CONNECTION_FAILED' not in str(error):
                raise
        else:
            raise AssertionError('Navigation did not report the unavailable proxy')
        assert len(hits) == before, 'Direct fallback reached destination'
    finally:
        stop_controller(controller, [])
    print('PASS: unavailable HTTP proxy did not reach the loopback origin', flush=True)

if __name__=='__main__':main()

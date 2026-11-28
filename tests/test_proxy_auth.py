import base64
import json
from pathlib import Path
import select
import socket
import socketserver
import tempfile
import threading
import unittest
import ssl
import subprocess
import shutil
import os
from unittest.mock import patch
from exradrect.proxy_check import ProxyInput,check_proxy,exact,parse_proxy
from exradrect.proxy_relay import AuthProxyRelay
from exradrect.proxy_vault import load_proxy,secret_path
from exradrect.model import browser_arguments
from exradrect.service import Profiles
from exradrect.store import Store


class Server(socketserver.ThreadingTCPServer):
    daemon_threads=True;block_on_close=False
    def handle_error(self,*args): pass


def tunnel(a,b):
    while True:
        ready,_,_=select.select([a,b],[],[],2)
        if not ready:return
        for current in ready:
            data=current.recv(65536)
            if not data:return
            (b if current is a else a).sendall(data)


def fixture_certificate(temp,powershell):
    key=Path(temp)/'key.pem';cert=Path(temp)/'cert.pem'
    script=r'''$ErrorActionPreference='Stop'
$rsa=[System.Security.Cryptography.RSA]::Create(2048)
$req=[System.Security.Cryptography.X509Certificates.CertificateRequest]::new('CN=localhost',$rsa,[System.Security.Cryptography.HashAlgorithmName]::SHA256,[System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
$san=[System.Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder]::new()
$san.AddDnsName('localhost');$req.CertificateExtensions.Add($san.Build())
$req.CertificateExtensions.Add([System.Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]::new($true,$false,0,$true))
$cert=$req.CreateSelfSigned([DateTimeOffset]::UtcNow.AddDays(-1),[DateTimeOffset]::UtcNow.AddDays(1))
[IO.File]::WriteAllText($env:EXRADRECT_TEST_KEY_PATH,$rsa.ExportPkcs8PrivateKeyPem())
[IO.File]::WriteAllText($env:EXRADRECT_TEST_CERT_PATH,$cert.ExportCertificatePem())
$cert.Dispose();$rsa.Dispose()'''
    result=subprocess.run([powershell,'-NoProfile','-NonInteractive','-Command',script],
                env={**os.environ,'EXRADRECT_TEST_KEY_PATH':str(key),'EXRADRECT_TEST_CERT_PATH':str(cert)},
                capture_output=True,timeout=10,creationflags=0x08000000)
    result.check_returncode()
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(cert,key)
    return cert,context


class AuthRelayTests(unittest.TestCase):
    def setUp(self):
        self.origin_hits=[]; self.destinations=[]; self.servers=[]; self.relays=[]
        outer=self
        class Origin(socketserver.BaseRequestHandler):
            def handle(self):
                value=self.request.recv(4096);outer.origin_hits.append(value);self.request.sendall(b'origin:'+value)
        self.origin=self.server(Origin)

    def server(self,handler,tls_context=None):
        server=Server(('127.0.0.1',0),handler);self.servers.append(server)
        if tls_context:server.socket=tls_context.wrap_socket(server.socket,server_side=True)
        threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.05},daemon=True).start()
        return server

    def upstream(self,scheme,tls_context=None,require_auth=True):
        outer=self
        class Upstream(socketserver.BaseRequestHandler):
            def handle(self):
                self.request.settimeout(3)
                if scheme=='http':
                    headers=b''
                    while not headers.endswith(b'\r\n\r\n'): headers+=exact(self.request,1)
                    token=b'Proxy-Authorization: Basic '+base64.b64encode(b'account:TEST-PASSWORD')
                    if require_auth and token not in headers:
                        self.request.sendall(b'HTTP/1.1 407 Rejected\r\n\r\n');return
                    if not require_auth:assert b'Proxy-Authorization:' not in headers
                    outer.destinations.append(headers.split(b'\r\n',1)[0])
                    if headers.startswith(b'GET '):
                        with socket.create_connection(outer.origin.server_address,timeout=3) as target:
                            target.sendall(headers)
                            tunnel(self.request,target)
                        return
                    self.request.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
                elif scheme=='socks4':
                    packet=exact(self.request,8)
                    assert packet[:2]==bytes((4,1))
                    def field():
                        value=bytearray()
                        while len(value)<256:
                            byte=exact(self.request,1)
                            if byte==bytes(1):return bytes(value)
                            value.extend(byte)
                        raise ValueError('Field too long')
                    user=field()
                    host=field() if packet[4:]==bytes((0,0,0,1)) else packet[4:]
                    if user!=(b'account' if require_auth else b''):
                        self.request.sendall(bytes((0,91))+bytes(6));return
                    outer.destinations.append((host,int.from_bytes(packet[2:4],'big')))
                    self.request.sendall(bytes((0,90))+bytes(6))
                else:
                    assert exact(self.request,2)==bytes((5,1))
                    method=2 if require_auth else 0
                    assert exact(self.request,1)==bytes((method,))
                    self.request.sendall(bytes((5,method)))
                    if require_auth:
                        assert exact(self.request,1)==b'\x01'
                        user=exact(self.request,exact(self.request,1)[0]);password=exact(self.request,exact(self.request,1)[0])
                        if user!=b'account' or password!=b'TEST-PASSWORD':
                            self.request.sendall(b'\x01\x01');return
                        self.request.sendall(b'\x01\x00')
                    v,c,r,kind=exact(self.request,4)
                    if kind==3:host=exact(self.request,exact(self.request,1)[0])
                    elif kind==1:host=exact(self.request,4)
                    else:host=exact(self.request,16)
                    port=int.from_bytes(exact(self.request,2),'big')
                    outer.destinations.append((host,port));self.request.sendall(b'\x05\x00\x00\x01'+bytes(6))
                with socket.create_connection(outer.origin.server_address,timeout=3) as target:tunnel(self.request,target)
        return self.server(Upstream,tls_context)

    def client(self,relay,host='target.invalid'):
        client=socket.create_connection((relay.endpoint['host'],relay.endpoint['port']),timeout=3)
        client.sendall(b'\x05\x01\x00');self.assertEqual(exact(client,2),b'\x05\x00')
        encoded=host.encode();client.sendall(b'\x05\x01\x00\x03'+bytes((len(encoded),))+encoded+self.origin.server_address[1].to_bytes(2,'big'))
        return client,exact(client,10)

    def tearDown(self):
        for relay in self.relays:relay.close()
        for server in self.servers:server.shutdown();server.server_close()

    def test_real_authenticated_http_and_socks_transfer(self):
        for scheme in ('http','socks5'):
            with self.subTest(scheme=scheme):
                upstream=self.upstream(scheme)
                relay=AuthProxyRelay(ProxyInput(scheme,'127.0.0.1',upstream.server_address[1],'account','TEST-PASSWORD'));self.relays.append(relay)
                client,response=self.client(relay)
                with client:
                    self.assertEqual(response[:2],b'\x05\x00')
                    client.sendall(b'browser-payload');self.assertEqual(exact(client,22),b'origin:browser-payload')
                self.assertNotIn(b'TEST-PASSWORD',self.origin_hits[-1])
        self.assertEqual(len(self.origin_hits),2)
        self.assertIn(b'target.invalid',self.destinations[0])
        self.assertEqual(self.destinations[1][0],b'target.invalid')

    def test_wrong_credentials_do_not_reach_destination(self):
        for scheme in ('http','socks5'):
            upstream=self.upstream(scheme)
            relay=AuthProxyRelay(ProxyInput(scheme,'127.0.0.1',upstream.server_address[1],'account','WRONG'));self.relays.append(relay)
            client,response=self.client(relay,'127.0.0.1')
            with client:self.assertNotEqual(response[1],0)
        self.assertEqual(self.origin_hits,[])

    def test_unavailable_proxy_has_no_direct_fallback(self):
        with socket.socket() as closed:
            closed.bind(('127.0.0.1',0));port=closed.getsockname()[1]
        relay=AuthProxyRelay(ProxyInput('http','127.0.0.1',port,'account','TEST-PASSWORD'));self.relays.append(relay)
        client,response=self.client(relay,'127.0.0.1')
        with client:self.assertNotEqual(response[1],0)
        self.assertEqual(self.origin_hits,[])

    def test_https_tls_remains_end_to_end(self):
        powershell=shutil.which('pwsh')
        if not powershell:self.skipTest('Fixture certificate generator requires PowerShell 7')
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            cert,context=fixture_certificate(temp,powershell)
            # HTTPS proxy: real TLS to the upstream, HTTP auth inside that TLS,
            # and no direct connection when the upstream certificate is untrusted.
            https_upstream=self.upstream('http',context)
            trusted_proxy=ssl.create_default_context(cafile=str(cert))
            with patch('exradrect.proxy_relay.ssl.create_default_context',return_value=trusted_proxy):
                relay=AuthProxyRelay(ProxyInput('https','localhost',https_upstream.server_address[1],'account','TEST-PASSWORD'));self.relays.append(relay)
                client,response=self.client(relay)
                with client:
                    self.assertEqual(response[1],0)
                    client.sendall(b'https-proxy');self.assertEqual(exact(client,18),b'origin:https-proxy')
            before=len(self.origin_hits)
            relay=AuthProxyRelay(ProxyInput('https','localhost',https_upstream.server_address[1],'account','TEST-PASSWORD'));self.relays.append(relay)
            client,response=self.client(relay)
            with client:self.assertNotEqual(response[1],0)
            self.assertEqual(relay.last_error_code,'proxy_tls_certificate_rejected')
            self.assertEqual(len(self.origin_hits),before)
            class TlsOrigin(socketserver.BaseRequestHandler):
                def handle(self):
                    with context.wrap_socket(self.request,server_side=True) as stream:
                        value=stream.recv(4096);stream.sendall(b'TLS:'+value)
            self.origin=self.server(TlsOrigin)
            upstream=self.upstream('socks5')
            relay=AuthProxyRelay(ProxyInput('socks5','127.0.0.1',upstream.server_address[1],'account','TEST-PASSWORD'));self.relays.append(relay)
            client,response=self.client(relay,'localhost');self.assertEqual(response[1],0)
            trusted=ssl.create_default_context(cafile=str(cert))
            with trusted.wrap_socket(client,server_hostname='localhost') as stream:
                stream.sendall(b'verified');self.assertEqual(exact(stream,12),b'TLS:verified')

    def test_diagnostic_reads_ip_through_each_protocol(self):
        powershell = shutil.which('pwsh')
        if not powershell:
            self.skipTest('Fixture certificate generator requires PowerShell 7')
        with tempfile.TemporaryDirectory() as temp:
            cert, tls = fixture_certificate(temp, powershell)
            hits = self.origin_hits

            class IpOrigin(socketserver.BaseRequestHandler):
                def handle(self):
                    with tls.wrap_socket(self.request, server_side=True) as stream:
                        request = bytearray()
                        while not request.endswith(b'\r\n\r\n'):
                            request.extend(exact(stream, 1))
                        hits.append(bytes(request))
                        body = b'{"ip":"203.0.113.19"}'
                        stream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: '
                                       + str(len(body)).encode() + b'\r\n\r\n' + body)

            self.origin = self.server(IpOrigin)
            trusted = ssl.create_default_context(cafile=str(cert))
            with patch('exradrect.proxy_check.TEST_HOST', 'localhost'), \
                    patch('exradrect.proxy_check.IPV4_TEST_HOST', 'localhost'), \
                    patch.object(ssl, 'create_default_context', return_value=trusted):
                for scheme in ('http', 'https', 'socks4', 'socks5'):
                    for authenticated in (False, True):
                        with self.subTest(scheme=scheme, authenticated=authenticated):
                            upstream = self.upstream('http' if scheme=='https' else scheme,
                                tls if scheme=='https' else None, require_auth=authenticated)
                            username = 'account' if authenticated else ''
                            password = 'TEST-PASSWORD' if authenticated and scheme!='socks4' else ''
                            proxy = ProxyInput(scheme, 'localhost', upstream.server_address[1], username, password)
                            result = check_proxy(proxy, timeout=3)
                            self.assertTrue(result['ok'], result)
                            self.assertEqual(result['external_ip'], '203.0.113.19')
                            self.assertEqual(result['authentication'], 'accepted' if authenticated else 'not_required')
                            self.assertNotIn(b'Proxy-Authorization:', hits[-1])
            self.assertEqual(len(hits), 8)


class ProxyVaultTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=Path.cwd());self.store=Store(self.temp.name)
        self.pid=self.store.create_many([{'name':'Авторизация'}])[0]
        self.service=Profiles(self.store,type('Idle',(),{'idle':lambda *args:None})())
        self.proxy=parse_proxy('127.0.0.1:1081:account:TEST-PASSWORD','socks5')

    def tearDown(self):self.store.close();self.temp.cleanup()

    def test_secret_encrypted_bound_and_not_exported(self):
        self.service.assign_proxy(self.pid,self.proxy,True)
        cfg=json.loads(self.store.get(self.pid)['config'])
        blob=secret_path(self.store,self.pid).read_bytes();self.assertNotIn(b'TEST-PASSWORD',blob)
        self.assertEqual(load_proxy(self.store,self.pid,cfg['proxy']).password,'TEST-PASSWORD')
        cfg['proxy']['port']+=1
        with self.assertRaises(ValueError):load_proxy(self.store,self.pid,cfg['proxy'])
        exported=Path(self.temp.name)/'export.json';self.service.export([self.pid],exported)
        for value in (exported.read_text(encoding='utf-8'), (self.store.root/'events.jsonl').read_text(encoding='utf-8')):
            self.assertNotIn('TEST-PASSWORD',value);self.assertNotIn('account',value)

    def test_metadata_failure_restores_previous_secret(self):
        self.service.assign_proxy(self.pid,self.proxy,True)
        path=secret_path(self.store,self.pid);before=path.read_bytes()
        with patch.object(self.store,'update',side_effect=RuntimeError('disk fixture')):
            with self.assertRaises(RuntimeError):self.service.assign_proxy(self.pid,parse_proxy('127.0.0.1:1081:account:CHANGED','socks5'),True)
        self.assertEqual(path.read_bytes(),before)

    @unittest.skipUnless(os.name == 'nt', 'Windows path length and DPAPI')
    def test_assign_and_read_secret_in_deep_store(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            root = Path(temp)
            initial_length = len(str(root / 'proxy-secrets' / (self.pid + '.dpapi')))
            for destination_length in (244, 275):
                with self.subTest(destination_length=destination_length):
                    store = Store(root / ('s' * (destination_length - initial_length - 1)))
                    try:
                        pid, = store.create_many([{'name': 'Deep path test'}])
                        path = secret_path(store, pid)
                        try:
                            Profiles(store, self.service.life).assign_proxy(pid, self.proxy)
                            endpoint = json.loads(store.get(pid)['config'])['proxy']
                            self.assertEqual(load_proxy(store, pid, endpoint), self.proxy)
                            self.assertNotIn(b'TEST-PASSWORD', path.read_bytes())
                            self.assertEqual(list(path.parent.iterdir()), [path])
                        finally:
                            path.unlink(missing_ok=True)
                    finally:
                        store.close()

    def test_managed_args_require_loopback_relay(self):
        cfg={'proxy':{'scheme':'socks5','host':'example.test','port':1081,'auth':'managed'}}
        with self.assertRaises(ValueError):browser_arguments('profile',cfg)
        args=browser_arguments('profile',cfg,{'scheme':'socks5','host':'127.0.0.1','port':12345,'auth':'none'})
        self.assertIn('--proxy-server=socks5://127.0.0.1:12345',args)
        self.assertFalse(any('example.test' in arg or 'TEST-PASSWORD' in arg for arg in args))

    def test_lifecycle_routes_browser_and_closes_relay(self):
        from exradrect.lifecycle import Lifecycle
        core=Path(self.temp.name)/'chrome.exe';core.write_bytes(b'fixture')
        life=Lifecycle(self.store,str(core),scanner=lambda:[])
        service=Profiles(self.store,life);service.assign_proxy(self.pid,self.proxy,True)
        child=unittest.mock.Mock();child.poll.return_value=None
        try:
            with patch('exradrect.lifecycle.subprocess.Popen',return_value=child) as popen:
                life.start(self.pid)
            relay=life.relays[self.pid]
            argv=popen.call_args.args[0]
            self.assertIn('--proxy-server=socks5://127.0.0.1:'+str(relay.endpoint['port']),argv)
            self.assertFalse(any('account' in arg or 'TEST-PASSWORD' in arg for arg in argv))
            child.poll.return_value=0;life.reconcile()
            self.assertNotIn(self.pid,life.relays)
            self.assertTrue(relay.stopping.is_set())
        finally:
            for relay in life.relays.values():relay.close()

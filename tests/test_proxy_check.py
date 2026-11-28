import base64
import io
import json
import socket
import ssl
import unittest
from unittest.mock import call, patch
from exradrect.proxy_check import IPV4_TEST_HOST, TEST_HOST, parse_proxy, check_proxy


class Wire:
    def __init__(self,reply): self.reply=reply; self.sent=[]; self.closed=False
    def recv(self,n):
        data=self.reply[:n]; self.reply=self.reply[n:]; return data
    def sendall(self,data): self.sent.append(data)
    def makefile(self,*args,**kwargs): return io.BytesIO(self.reply)
    def close(self): self.closed=True


class ProxyCheckTests(unittest.TestCase):
    def test_bare_userinfo_and_socks_remote_dns_alias(self):
        expected=parse_proxy('socks5://user:p%40ss%3Dword%3Avalue@example.test:1081')
        for raw in ['socks5h://user:p%40ss%3Dword%3Avalue@example.test:1081',
                    'user:p%40ss%3Dword%3Avalue@example.test:1081']:
            actual=parse_proxy(raw,'socks5h')
            self.assertEqual(actual,expected)
            self.assertEqual(actual.password,'p@ss=word:value')
        self.assertEqual(parse_proxy('user:p%25word@[::1]:1081','socks5h').host,'::1')
        self.assertEqual(parse_proxy('example.test:1081','socks5h').scheme,'socks5')
        legacy=parse_proxy('example.test:1081:user:p@ss:word','socks5')
        self.assertEqual((legacy.username,legacy.password),('user','p@ss:word'))

    def test_parse_formats_and_redact_repr(self):
        a=parse_proxy('example.test:1081:account:TOP-SECRET','socks5')
        b=parse_proxy('socks5://account:TOP-SECRET@example.test:1081')
        self.assertEqual(a,b)
        self.assertNotIn('TOP-SECRET',repr(a))
        self.assertNotIn('account',repr(a))
        self.assertEqual(parse_proxy('[::1]:8080').host,'::1')
        self.assertEqual(parse_proxy('http://a:p%3Aq@example.test:80').password,'p:q')

    def test_invalid_inputs_do_not_echo_secrets(self):
        for raw in ['host:0:user:TOP-SECRET','host:1:user:','http://u:TOP-SECRET@host:1/path','host:2:user:TOP-SECRET\r\nInjected:x','ssh://host:1']:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError) as error: parse_proxy(raw)
                self.assertNotIn('TOP-SECRET',str(error.exception))

    def run_wire(self,proxy,wire):
        context=unittest.mock.Mock()
        context.wrap_socket.return_value=wire
        with patch('exradrect.proxy_check.socket.create_connection',return_value=wire) as connect, patch('exradrect.proxy_check.ssl.create_default_context',return_value=context):
            result=check_proxy(proxy)
        self.assertEqual(connect.call_count,1)
        self.assertEqual(connect.call_args.args[0],(proxy.host,proxy.port))
        self.assertTrue(wire.closed)
        self.assertNotIn('TOP-SECRET',json.dumps(result))
        return result,context

    def test_http_407_stops_before_target_tls(self):
        proxy=parse_proxy('example.test:3130:account:TOP-SECRET')
        wire=Wire(b'HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n')
        result,context=self.run_wire(proxy,wire)
        self.assertFalse(result['ok']); self.assertEqual(result['authentication'],'rejected')
        context.wrap_socket.assert_not_called()
        self.assertIn(base64.b64encode(b'account:TOP-SECRET'),wire.sent[0])

    def test_http_success_reads_https_ip(self):
        proxy=parse_proxy('example.test:3130:account:TOP-SECRET')
        body=b'{"ip":"203.0.113.7"}'
        wire=Wire(b'HTTP/1.1 200 Connection established\r\n\r\nHTTP/1.1 200 OK\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body)
        result,context=self.run_wire(proxy,wire)
        self.assertTrue(result['ok']); self.assertEqual(result['external_ip'],'203.0.113.7')
        self.assertEqual(result['authentication'],'accepted')
        self.assertEqual(context.wrap_socket.call_args.kwargs['server_hostname'],TEST_HOST)

    def test_interrogates_ipv6_proxy_and_reads_ipv6_exit(self):
        proxy = parse_proxy('socks5://[2001:db8::19]:1080')
        body = b'{"ip":"2001:0db8:0:0:0:0:0:7"}'
        wire = Wire(b'\x05\x00\x05\x00\x00\x04' + bytes(18)
                    + b'HTTP/1.1 200 OK\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)
        result, context = self.run_wire(proxy, wire)
        self.assertTrue(result['ok'])
        self.assertEqual(result['external_ip'], '2001:db8::7')
        self.assertIn(TEST_HOST.encode(), wire.sent[1])
        self.assertEqual(context.wrap_socket.call_args.kwargs['server_hostname'], TEST_HOST)

    def test_ipv4_fallback_uses_same_proxy_after_tunnel_rejection(self):
        proxy = parse_proxy('192.0.2.19:8080')
        rejected = Wire(b'HTTP/1.1 502 Bad Gateway\r\n\r\n')
        body = b'{"ip":"203.0.113.7"}'
        accepted = Wire(b'HTTP/1.1 200 Connection established\r\n\r\n'
                        b'HTTP/1.1 200 OK\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)
        with patch('exradrect.proxy_check.socket.create_connection', side_effect=(rejected, accepted)) as connect, \
                patch('exradrect.proxy_check.ssl.create_default_context') as context:
            context.return_value.wrap_socket.return_value = accepted
            result = check_proxy(proxy)
        upstream = call(('192.0.2.19', 8080), timeout=8)
        self.assertEqual(connect.call_args_list, [upstream, upstream])
        self.assertTrue(rejected.closed and accepted.closed)
        self.assertTrue(result['ok'])
        self.assertEqual(result['external_ip'], '203.0.113.7')
        self.assertIn(f'CONNECT {TEST_HOST}:443'.encode(), rejected.sent[0])
        self.assertIn(f'CONNECT {IPV4_TEST_HOST}:443'.encode(), accepted.sent[0])
        self.assertEqual(context.return_value.wrap_socket.call_args.kwargs['server_hostname'], IPV4_TEST_HOST)

    def test_socks_success_uses_remote_dns_and_no_auth_to_service(self):
        proxy=parse_proxy('example.test:1081:account:TOP-SECRET','socks5')
        body=b'{"ip":"203.0.113.8"}'
        wire=Wire(b'\x05\x02\x01\x00\x05\x00\x00\x01'+bytes(6)+b'HTTP/1.1 200 OK\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body)
        result,_=self.run_wire(proxy,wire)
        self.assertTrue(result['ok']); self.assertEqual(wire.sent[0],b'\x05\x01\x02')
        self.assertIn(TEST_HOST.encode(),wire.sent[2])
        self.assertNotIn(b'TOP-SECRET',wire.sent[-1])

    def test_socks_wrong_password_never_opens_tunnel(self):
        proxy=parse_proxy('example.test:1081:account:TOP-SECRET','socks5')
        wire=Wire(b'\x05\x02\x01\x01')
        result,context=self.run_wire(proxy,wire)
        self.assertEqual(result['error_code'],'socks_credentials_rejected')
        self.assertEqual(len(wire.sent),2); context.wrap_socket.assert_not_called()

    def test_dns_and_tcp_failure_report_different_stages(self):
        for error,code in [(socket.gaierror(11001,'TOP-SECRET'),'dns_failed'),(PermissionError(10013,'TOP-SECRET'),'connection_failed')]:
            with patch('exradrect.proxy_check.socket.create_connection',side_effect=error) as connect:
                result=check_proxy(parse_proxy('example.test:1081'))
            self.assertEqual(connect.call_count,1)
            self.assertEqual(result['error_code'],code)
            self.assertNotIn('TOP-SECRET',json.dumps(result))
            self.assertIsNone(result['external_ip'])

    def test_certificate_failure_is_not_bypassed(self):
        proxy=parse_proxy('example.test:80')
        wire=Wire(b'HTTP/1.1 200 OK\r\n\r\n')
        with patch('exradrect.proxy_check.socket.create_connection',return_value=wire) as connect, patch('exradrect.proxy_check.ssl.create_default_context') as context:
            context.return_value.wrap_socket.side_effect=ssl.SSLCertVerificationError('fixture')
            result=check_proxy(proxy)
        self.assertEqual(result['error_code'],'tls_certificate_rejected')
        connect.assert_called_once()
        self.assertTrue(wire.closed)

    def test_bad_ip_and_redirect_not_reported_as_success(self):
        for status,body in [(200,b'{"ip":"not-an-ip"}'),(200,b'{"ip":42}'),(302,b'')]:
            wire=Wire(b'HTTP/1.1 200 OK\r\n\r\nHTTP/1.1 '+str(status).encode()+b' Test\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body)
            result,_=self.run_wire(parse_proxy('example.test:80'),wire)
            self.assertFalse(result['ok']); self.assertIsNone(result['external_ip'])

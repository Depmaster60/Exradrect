import base64
import socket
import ssl
import unittest
from unittest.mock import patch

from exradrect.proxy_auto import ProxyDetectionError, detect_proxy
from exradrect.proxy_check import IPV4_TEST_HOST, TEST_HOST, parse_proxy


class ProbeSocket:
    def __init__(self, *reply, peer=('192.0.2.5', 8080)):
        self.fragments = iter(reply)
        self.sent = []
        self.closed = False
        self.peer = peer

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def settimeout(self, _):
        pass

    def getpeername(self):
        return self.peer

    def sendall(self, request):
        self.sent.append(request)

    def recv(self, _):
        return next(self.fragments, b'')


class ProxyDetectionTests(unittest.TestCase):
    def setUp(self):
        self.connect = self.enterContext(patch('exradrect.proxy_auto.socket.create_connection'))
        self.context = self.enterContext(patch('exradrect.proxy_auto.ssl.create_default_context')).return_value
        wrong_protocol = ssl.SSLError()
        wrong_protocol.reason = 'WRONG_VERSION_NUMBER'
        self.context.wrap_socket.side_effect = wrong_protocol

    def test_secure_http_proxy_has_priority_and_uses_verified_context(self):
        proxy = parse_proxy('account:TEST-PASSWORD@[2001:db8::4]:8080')
        connection = ProbeSocket()
        secured = ProbeSocket(b'HTTP/1.1 407 Proxy Authentication Required\r\n')
        self.connect.return_value = connection
        self.context.wrap_socket.side_effect = None
        self.context.wrap_socket.return_value = secured

        result = detect_proxy(proxy)

        self.assertEqual(result, parse_proxy('https://account:TEST-PASSWORD@[2001:db8::4]:8080'))
        self.context.wrap_socket.assert_called_once_with(connection, server_hostname=proxy.host)
        self.assertEqual(self.connect.call_args.args[0], ('2001:db8::4', 8080))
        self.connect.assert_called_once()
        self.assertTrue(connection.closed and secured.closed)
        self.assertEqual(connection.sent, [])
        self.assertTrue(secured.sent[0].startswith(b'CONNECT '))
        self.assertNotIn(b'Proxy-Authorization:', secured.sent[0])
        self.assertNotIn(base64.b64encode(b'account:TEST-PASSWORD'), secured.sent[0])

    def test_detects_plain_http_or_socks_and_preserves_credentials(self):
        scenarios = [
            ('http', parse_proxy('http://name:secret@192.0.2.5:8080'),
             (b'HTTP/1.1 200 Connection established\r\n',)),
            ('socks5', parse_proxy('http://name:secret@192.0.2.5:8080'),
             (b'\x05', b'\x02')),
            ('socks4', parse_proxy('socks4://name@[2001:db8::4]:1080'),
             (b'\x00\x5b', bytes(6))),
        ]
        for scheme, proxy, response in scenarios:
            with self.subTest(scheme=scheme):
                self.connect.reset_mock()
                attempts = [ProbeSocket(peer=(proxy.host, proxy.port))]
                if scheme == 'socks5':
                    attempts.append(ProbeSocket())
                attempts.append(ProbeSocket(*response))
                self.connect.side_effect = attempts
                result = detect_proxy(proxy)
                self.assertEqual(result.scheme, scheme)
                self.assertEqual((result.username, result.password), (proxy.username, proxy.password))
                self.assertEqual([invocation.args[0] for invocation in self.connect.call_args_list],
                                 [(proxy.host, proxy.port)] * len(attempts))
                for stream in attempts:
                    self.assertTrue(stream.closed)
                    self.assertNotIn(b'secret', b''.join(stream.sent))
                    self.assertNotIn(b'name', b''.join(stream.sent))

    def test_untrusted_tls_never_attempts_plaintext(self):
        proxy = parse_proxy('proxy.invalid:8080')
        connection = self.connect.return_value = ProbeSocket()
        self.context.wrap_socket.side_effect = ssl.SSLCertVerificationError('internal data')

        with self.assertRaises(ProxyDetectionError) as caught:
            detect_proxy(proxy)

        self.assertEqual(caught.exception.code, 'proxy_tls_certificate_rejected')
        self.assertNotIn('internal data', str(caught.exception))
        self.connect.assert_called_once()
        self.assertEqual(connection.sent, [])

    def test_http_gateway_error_retries_ipv4_only_through_same_proxy(self):
        proxy = parse_proxy('http://name:secret@192.0.2.5:8080')
        first = ProbeSocket(b'HTTP/1.1 502 Bad Gateway\r\n')
        second = ProbeSocket(b'HTTP/1.1 200 Connection established\r\n')
        self.connect.side_effect = [ProbeSocket(), first, second]

        self.assertEqual(detect_proxy(proxy), proxy)

        self.assertTrue(first.sent[0].startswith(f'CONNECT {TEST_HOST}:443'.encode()))
        self.assertTrue(second.sent[0].startswith(f'CONNECT {IPV4_TEST_HOST}:443'.encode()))
        for invocation in self.connect.call_args_list:
            self.assertEqual(invocation.args[0], (proxy.host, proxy.port))
        for stream in (first, second):
            self.assertNotIn(b'Proxy-Authorization:', stream.sent[0])

    def test_regular_http_service_without_connect_is_not_recognized_as_proxy(self):
        proxy = parse_proxy('proxy.invalid:8080')
        self.connect.side_effect = [ProbeSocket(), ProbeSocket(b'HTTP/1.1 405 Method Not Allowed\r\n'),
                                    ProbeSocket(b'HTTP/1.1 400 Bad Request\r\n'), ProbeSocket()]
        with self.assertRaises(ProxyDetectionError) as caught:
            detect_proxy(proxy)
        self.assertEqual(caught.exception.code, 'proxy_protocol_unknown')
        self.assertEqual(self.connect.call_count, 4)

    def test_endpoint_lookup_failure_keeps_raw_error_private(self):
        self.connect.side_effect = socket.gaierror(11001, 'internal data')
        with self.assertRaises(ProxyDetectionError) as caught:
            detect_proxy(parse_proxy('proxy.invalid:8080'))
        self.assertEqual(caught.exception.code, 'dns_failed')
        self.assertNotIn('internal data', str(caught.exception))
        self.connect.assert_called_once()

    def test_later_probes_use_the_address_chosen_on_first_connect(self):
        proxy = parse_proxy('proxy.invalid:8080')
        self.connect.side_effect = [ProbeSocket(peer=('fe80::4', 8080, 0, 7)),
                                    ProbeSocket(b'HTTP/1.1 200 Connection established\r\n')]
        self.assertEqual(detect_proxy(proxy), proxy)
        self.assertEqual([invocation.args[0] for invocation in self.connect.call_args_list],
                         [('proxy.invalid', 8080), ('fe80::4%7', 8080)])
        self.assertEqual(self.context.wrap_socket.call_args.kwargs['server_hostname'], 'proxy.invalid')

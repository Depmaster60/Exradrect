import copy
import json
import ssl
import unittest
from unittest.mock import Mock,patch
from exradrect.proxy_check import parse_proxy
from exradrect.proxy_geo import diagnose_proxy,parse_geo,resolve_proxy_geo,GEO_HOST
from tests.test_proxy_check import Wire


PAYLOAD={'success':True,'ip':'8.8.8.8','country_code':'US','timezone':{'id':'America/Los_Angeles'},
         'latitude':37.4,'longitude':-122.1}


class ProxyGeoTests(unittest.TestCase):
    def test_parse_valid_and_unknown_language_country(self):
        result=parse_geo(PAYLOAD)
        self.assertEqual(result['environment'],{'timezone':'America/Los_Angeles','languages':['en-US','en']})
        self.assertEqual(result['geolocation']['accuracy'],100000)
        unknown=copy.deepcopy(PAYLOAD);unknown['country_code']='AQ'
        self.assertNotIn('languages',parse_geo(unknown)['environment'])

    def test_invalid_payloads_are_rejected_without_echoing_provider_details(self):
        for values in [{'success':False,'message':'SECRET'}, {'ip':'127.0.0.1'},{'ip':'100.64.1.1'},
                       {'timezone':{'id':'SECRET\r\nInjected: yes'}},{'latitude':float('nan')},
                       {'longitude':181},{'latitude':True},{'country_code':'us'}]:
            with self.subTest(values=values):
                payload=copy.deepcopy(PAYLOAD);payload.update(values)
                with self.assertRaises(ValueError) as caught:parse_geo(payload)
                self.assertNotIn('SECRET',str(caught.exception))

    def response(self,payload=PAYLOAD,status=200):
        body=json.dumps(payload).encode()
        return b'HTTP/1.1 '+str(status).encode()+b' Reply\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body

    def test_geoip_http_and_socks_use_only_upstream_and_keep_auth_out_of_origin(self):
        for scheme,prefix in [('http',b'HTTP/1.1 200 Established\r\n\r\n'),
                              ('socks5',b'\x05\x02\x01\x00\x05\x00\x00\x01'+bytes(6))]:
            with self.subTest(scheme=scheme):
                wire=Wire(prefix+self.response());context=Mock();context.wrap_socket.return_value=wire
                proxy=parse_proxy(scheme+'://account:TOP-SECRET@proxy.invalid:1081')
                with patch('exradrect.proxy_geo.socket.create_connection',return_value=wire) as connect,patch('exradrect.proxy_geo.ssl.create_default_context',return_value=context):
                    result=resolve_proxy_geo(proxy)
                self.assertEqual(connect.call_args.args[0],('proxy.invalid',1081));self.assertEqual(connect.call_count,1)
                context.wrap_socket.assert_called_once_with(wire,server_hostname=GEO_HOST)
                self.assertEqual(result['external_ip'],'8.8.8.8');self.assertTrue(wire.closed)
                request=wire.sent[-1]
                self.assertIn(b'Host: ipwho.is\r\n',request)
                self.assertNotIn(b'TOP-SECRET',request);self.assertNotIn(b'Proxy-Authorization',request)
                self.assertIn(GEO_HOST.encode(),b''.join(wire.sent[:-1]))

    def test_proxy_failure_never_retries_direct(self):
        with patch('exradrect.proxy_geo.socket.create_connection',side_effect=OSError('TOP-SECRET')) as connect:
            with self.assertRaises(ValueError) as caught:resolve_proxy_geo(parse_proxy('proxy.invalid:1081'))
        self.assertEqual(connect.call_count,1);self.assertNotIn('TOP-SECRET',str(caught.exception))

    def test_catalogue_geo_queries_the_confirmed_ipv6_through_the_proxy(self):
        address = '2001:4860:4860::8888'
        payload = {**PAYLOAD, 'ip': address}
        proxy = parse_proxy('http://[2001:db8::19]:8080')
        wire = Wire(b'HTTP/1.1 200 Established\r\n\r\n' + self.response(payload))
        context = Mock()
        context.wrap_socket.return_value = wire
        with patch('exradrect.proxy_check.check_proxy', return_value={'ok': True, 'external_ip': address}), \
                patch('exradrect.proxy_geo.socket.create_connection', return_value=wire) as connect, \
                patch('exradrect.proxy_geo.ssl.create_default_context', return_value=context):
            result = diagnose_proxy(proxy)
        connect.assert_called_once_with((proxy.host, proxy.port), timeout=10)
        self.assertEqual(result['external_ip'], address)
        self.assertEqual(result['country_code'], 'US')
        self.assertTrue(wire.sent[-1].startswith(f'GET /{address}?fields='.encode()))
        self.assertTrue(wire.closed)

    def test_tls_rejected_and_service_error_do_not_change_mode(self):
        proxy=parse_proxy('proxy.invalid:1081')
        wire=Wire(b'HTTP/1.1 200 Established\r\n\r\n')
        context=Mock();context.wrap_socket.side_effect=ssl.SSLCertVerificationError('TOP-SECRET')
        with patch('exradrect.proxy_geo.socket.create_connection',return_value=wire),patch('exradrect.proxy_geo.ssl.create_default_context',return_value=context):
            with self.assertRaises(ValueError) as caught:resolve_proxy_geo(proxy)
        self.assertTrue(wire.closed);self.assertNotIn('TOP-SECRET',str(caught.exception))
        wire=Wire(b'HTTP/1.1 200 Established\r\n\r\n'+self.response({'message':'TOP-SECRET'},429))
        context=Mock();context.wrap_socket.return_value=wire
        with patch('exradrect.proxy_geo.socket.create_connection',return_value=wire),patch('exradrect.proxy_geo.ssl.create_default_context',return_value=context):
            with self.assertRaisesRegex(ValueError,'429'):resolve_proxy_geo(proxy)
        self.assertTrue(wire.closed)

    def test_no_proxy_means_no_network(self):
        with patch('exradrect.proxy_geo.socket.create_connection') as connect:
            with self.assertRaises(ValueError):resolve_proxy_geo(None)
        connect.assert_not_called()

    def test_oversized_response_is_rejected(self):
        wire=Wire(b'HTTP/1.1 200 Established\r\n\r\n'+self.response({'data':'x'*33000}))
        context=Mock();context.wrap_socket.return_value=wire
        with patch('exradrect.proxy_geo.socket.create_connection',return_value=wire),patch('exradrect.proxy_geo.ssl.create_default_context',return_value=context):
            with self.assertRaisesRegex(ValueError,'слишком большой'):resolve_proxy_geo(parse_proxy('proxy.invalid:1081'))
        self.assertTrue(wire.closed)

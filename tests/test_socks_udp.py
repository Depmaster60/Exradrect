import socket
import time
import unittest
from exradrect.proxy_check import ProxyFailure,exact,ProxyInput
from exradrect.proxy_relay import AuthProxyRelay
from exradrect.socks_udp import SocksUdpAssociation,WebRtcUdpGateway,pack_datagram,unpack_datagram,udp_error_text
from tests.udp_fixture import UdpFixture


class SocksUdpTests(unittest.TestCase):
    def test_real_authenticated_association_domain_and_control_lifetime(self):
        fixture=UdpFixture();association=None
        try:
            association=SocksUdpAssociation(fixture.proxy(),timeout=1)
            port=fixture.origin.getsockname()[1]
            association.send(pack_datagram('udp-target.invalid',port,b'hello'))
            host,received_port,payload=unpack_datagram(association.receive())
            self.assertEqual((host,received_port,payload),('127.0.0.1',port,b'echo:hello'))
            self.assertIn(('udp-target.invalid',port),fixture.targets)
            fixture.controls[0].shutdown(socket.SHUT_RDWR);fixture.controls[0].close()
            deadline=time.monotonic()+1
            while association.alive() and time.monotonic()<deadline:time.sleep(.01)
            with self.assertRaises(ProxyFailure):association.send(pack_datagram('127.0.0.1',port,b'after close'))
        finally:
            if association:association.close()
            fixture.close()

    def test_gateway_routes_two_clients_through_independent_associations(self):
        fixture=UdpFixture();gateway=WebRtcUdpGateway(fixture.proxy());clients=[]
        try:
            for payload in (b'first',b'second'):
                client=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);client.settimeout(2);clients.append(client)
                client.sendto(pack_datagram('udp-target.invalid',fixture.origin.getsockname()[1],payload),('127.0.0.1',gateway.port))
                self.assertEqual(unpack_datagram(client.recv(65535))[2],b'echo:'+payload)
            self.assertEqual(len(set(fixture.associate_ports)),2)
            self.assertTrue(all(source[1] in fixture.associate_ports for source in fixture.origin_sources))
        finally:
            for client in clients:client.close()
            gateway.close();fixture.close()

    def test_standard_local_relay_udp_associate(self):
        fixture=UdpFixture();relay=AuthProxyRelay(fixture.proxy());association=None
        try:
            association=SocksUdpAssociation(ProxyInput('socks5','127.0.0.1',relay.endpoint['port']),timeout=2)
            association.send(pack_datagram('udp-target.invalid',fixture.origin.getsockname()[1],b'relay'))
            self.assertEqual(unpack_datagram(association.receive())[2],b'echo:relay')
        finally:
            if association:association.close()
            relay.close();fixture.close()

    def test_denied_udp_and_wrong_credentials_do_not_reach_origin(self):
        for denied in (False,True):
            fixture=UdpFixture(deny=denied)
            try:
                proxy=fixture.proxy()
                if not denied:proxy=ProxyInput(proxy.scheme,proxy.host,proxy.port,'account','WRONG')
                with self.assertRaises(ProxyFailure) as caught:SocksUdpAssociation(proxy,timeout=1)
                self.assertEqual(caught.exception.code,'socks_udp_reply_7' if denied else 'socks_credentials_rejected')
                self.assertIn('0x07' if denied else 'логин или пароль',udp_error_text(caught.exception))
                self.assertEqual(fixture.origin_sources,[])
            finally:fixture.close()

    def test_safe_diagnostics_distinguish_network_failure_from_udp_rejection(self):
        for error,expected in [(TimeoutError('SECRET'),'вовремя'),(socket.gaierror('SECRET'),'определить адрес'),
                (OSError('SECRET'),'подключиться'),(ProxyFailure('socks_udp_reply_2'),'0x02'),
                (ProxyFailure('socks_auth_method_rejected'),'способ авторизации')]:
            message=udp_error_text(error)
            self.assertIn(expected,message);self.assertNotIn('SECRET',message)
            self.assertIn('прямой UDP не включён',message)

    def test_denied_gateway_has_no_direct_udp_fallback(self):
        fixture=UdpFixture(deny=True);gateway=WebRtcUdpGateway(fixture.proxy())
        client=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);client.settimeout(.3)
        try:
            client.sendto(pack_datagram('127.0.0.1',fixture.origin.getsockname()[1],b'must-not-arrive'),('127.0.0.1',gateway.port))
            with self.assertRaises(socket.timeout):client.recv(65535)
            self.assertEqual(fixture.origin_sources,[]);self.assertEqual(fixture.targets,[])
        finally:client.close();gateway.close();fixture.close()

    def test_standard_udp_association_rejects_a_second_client_source(self):
        fixture=UdpFixture();relay=AuthProxyRelay(fixture.proxy());association=None;other=None
        try:
            association=SocksUdpAssociation(ProxyInput('socks5','127.0.0.1',relay.endpoint['port']),timeout=1)
            frame=pack_datagram('udp-target.invalid',fixture.origin.getsockname()[1],b'owner')
            association.send(frame);self.assertEqual(unpack_datagram(association.receive())[2],b'echo:owner')
            other=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            other.sendto(frame,association.udp.getpeername());time.sleep(.1)
            self.assertEqual(len(fixture.origin_sources),1)
        finally:
            if other:other.close()
            if association:association.close()
            relay.close();fixture.close()

    def test_fragmented_invalid_and_ipv6_frames(self):
        frame=pack_datagram('2001:db8::7',3478,b'test')
        self.assertEqual(unpack_datagram(frame),('2001:db8::7',3478,b'test'))
        for packet in (b'',b'\0\0\1'+frame[3:],frame[:8],b'\0\0\0\x03\0\0\0'):
            with self.assertRaises(ProxyFailure):unpack_datagram(packet)

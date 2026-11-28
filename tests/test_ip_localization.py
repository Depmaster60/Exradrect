"""One prelaunch lookup, selected proxy priority, no device-data fallback."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from exradrect.lifecycle import Lifecycle
from exradrect.model import browser_arguments
from exradrect.proxy_check import parse_proxy
from exradrect.proxy_geo import GEO_HOST,effective_environment,needs_timezone_lookup,parse_geo,resolve_connection_geo
from exradrect.store import Store
from tests.test_proxy_check import Wire


AUTO={'timezone_mode':'proxy','languages_mode':'proxy','geolocation_mode':'proxy'}
PAYLOAD={'success':True,'ip':'8.8.8.8','country_code':'EE','timezone':{'id':'Europe/Tallinn'},'latitude':59.4,'longitude':24.7}


class IpLocalizationTests(unittest.TestCase):
    def test_every_auto_field_requires_an_ip_result_without_proxy(self):
        cfg={'proxy':None,'environment':AUTO}
        self.assertTrue(needs_timezone_lookup(cfg))
        with self.assertRaises(ValueError):effective_environment(cfg)
        env=effective_environment(cfg,parse_geo(PAYLOAD))
        self.assertEqual(env['timezone'],'Europe/Tallinn')
        self.assertEqual(env['languages'],['et-EE','et','en-US','en'])
        self.assertEqual(env['geolocation']['latitude'],59.4)
        self.assertIn('--lang=et',browser_arguments('fixture',{'environment':env}))
        for field in AUTO:
            with self.subTest(field=field):
                partial={'proxy':None,'environment':{field:'proxy'}}
                self.assertTrue(needs_timezone_lookup(partial))
                with self.assertRaises(ValueError):effective_environment(partial)

    def test_no_proxy_lookup_uses_os_route_with_verified_https(self):
        body=json.dumps(PAYLOAD).encode();wire=Wire(b'HTTP/1.1 200 OK\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body)
        tls=Mock();tls.wrap_socket.return_value=wire
        with patch('exradrect.proxy_geo.socket.create_connection',return_value=wire) as connect,patch('exradrect.proxy_geo.ssl.create_default_context',return_value=tls):
            result=resolve_connection_geo(None)
        connect.assert_called_once_with((GEO_HOST,443),timeout=10)
        tls.wrap_socket.assert_called_once_with(wire,server_hostname=GEO_HOST)
        self.assertEqual(result['route'],'system');self.assertTrue(wire.closed)
        self.assertNotIn(b'CONNECT ',b''.join(wire.sent))

    def test_assigned_proxy_never_falls_back_to_system_route(self):
        proxy=parse_proxy('socks5://proxy.invalid:1081')
        with patch('exradrect.proxy_geo.resolve_proxy_geo',side_effect=ValueError('offline')) as upstream,patch('exradrect.proxy_geo._fetch_geo') as direct:
            with self.assertRaises(ValueError):resolve_connection_geo(proxy)
            upstream.assert_called_once_with(proxy,10);direct.assert_not_called()

    def test_one_result_is_applied_before_launch_without_changing_saved_modes(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            store=Store(temporary);core=Path(temporary)/'chrome.exe';core.write_bytes(b'fixture')
            try:
                pid=store.create_many([{'environment':AUTO}])[0];original=store.get(pid)['config']
                life=Lifecycle(store,str(core),scanner=lambda:[])
                with patch('exradrect.proxy_geo.resolve_connection_geo',return_value=parse_geo(PAYLOAD)) as resolve,patch('exradrect.environment_runtime.launch_environment',return_value=Mock()) as launch:
                    life.start(pid)
                resolve.assert_called_once_with(None)
                self.assertEqual(launch.call_args.args[3]['timezone'],'Europe/Tallinn')
                self.assertEqual(launch.call_args.args[3]['geolocation']['longitude'],24.7)
                self.assertIn('--lang=et',launch.call_args.args[1])
                self.assertEqual(store.get(pid)['config'],original)
                prefs=json.loads((store.path(pid)/'Default'/'Preferences').read_text(encoding='utf-8'))
                self.assertEqual(prefs['intl']['accept_languages'],'et-EE,et,en-US,en')
            finally:store.close()

    def test_failed_lookup_stops_before_browser_or_preferences(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            store=Store(temporary);core=Path(temporary)/'chrome.exe';core.write_bytes(b'fixture')
            try:
                pid=store.create_many([{'environment':AUTO}])[0];life=Lifecycle(store,str(core),scanner=lambda:[])
                with patch('exradrect.proxy_geo.resolve_connection_geo',side_effect=ValueError('offline')),patch('exradrect.environment_runtime.launch_environment') as launch:
                    with self.assertRaises(ValueError):life.start(pid)
                launch.assert_not_called();self.assertEqual(store.get(pid)['state'],'stopped')
                self.assertFalse((store.path(pid)/'Default'/'Preferences').exists())
            finally:store.close()


if __name__=='__main__':unittest.main()

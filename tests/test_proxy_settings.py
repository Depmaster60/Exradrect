import json
import tempfile
import unittest
from unittest.mock import patch
from exradrect.proxy_settings import new_environment,bind_ip_environment
from exradrect.proxy_check import parse_proxy
from exradrect.model import browser_arguments
from exradrect.store import Store
from exradrect.service import Profiles
from exradrect.proxy_geo import effective_environment


class ProxySettingsTests(unittest.TestCase):
    def test_replacing_or_removing_socks_proxy_restores_protected_webrtc(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Store(temp)
            try:
                service = Profiles(store, type('Idle', (), {'idle': lambda *args: None})())
                for replacement in (None, parse_proxy('http://localhost:8080')):
                    pid = store.create_many([{
                        'proxy': {'scheme': 'socks5', 'host': 'localhost', 'port': 1080, 'auth': 'none'},
                        'environment': {'webrtc': 'socks5_udp'},
                    }])[0]
                    service.assign_proxy(pid, replacement)
                    cfg = json.loads(store.get(pid)['config'])
                    self.assertNotIn('webrtc', cfg['environment'])
                    self.assertIn('--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
                                  browser_arguments('fixture', cfg))
            finally:
                store.close()

    def test_new_profile_defaults_use_only_available_native_features(self):
        with patch('exradrect.native_persona.capabilities', return_value={
            'webgl_info', 'webgpu_info', 'voices_filtered', 'media_synthetic',
        }):
            defaults = new_environment(browser='fixture.exe')
        self.assertEqual(defaults['gpu'], 'amd_radeon_610m')
        self.assertEqual(defaults['webgpu_mode'], 'webgl')
        self.assertEqual(defaults['geolocation_permission'], 'ask')
        self.assertEqual(defaults['ui_language_mode'], 'language')
        self.assertEqual(defaults['screen'], {'width': 1920, 'height': 1080, 'scale': 1})
        self.assertEqual(defaults['media'], 'synthetic')
        self.assertEqual(defaults['voice_language'], 'ru')
        self.assertNotIn('gpu', new_environment())
        self.assertNotIn('media', new_environment())

    def test_defaults_are_independent_and_manual_choices_are_preserved(self):
        first=new_environment();first['timezone_mode']='device'
        self.assertEqual(new_environment()['timezone_mode'],'proxy')
        self.assertEqual(new_environment({'timezone_mode':'device'})['timezone_mode'],'device')

    def test_proxy_binding_discards_stale_locale_values(self):
        old={'timezone':'Asia/Novosibirsk','geolocation':{'latitude':0,'longitude':0,'accuracy':10},
             'languages':['ru'],'ui_language':'ru','webrtc':'real','cpu':4}
        bound=bind_ip_environment(old)
        self.assertIn('timezone',old);self.assertNotIn('timezone',bound)
        self.assertEqual(bound['cpu'],4);self.assertNotIn('ui_language',bound)
        result=effective_environment({'environment':bound},{'external_ip':'8.8.8.8','environment':{'timezone':'Europe/Tallinn','languages':['et-EE','et','en-US','en']},'geolocation':{'latitude':59,'longitude':24,'accuracy':100000}})
        self.assertEqual(result['timezone'],'Europe/Tallinn');self.assertEqual(result['languages'][0],'et-EE')

    def test_any_proxy_assignment_can_set_ip_and_disable_direct_udp(self):
        with tempfile.TemporaryDirectory() as temp:
            store=Store(temp)
            try:
                service=Profiles(store,type('Idle',(),{'idle':lambda *a:None})())
                for scheme in ('http','https','socks5'):
                    pid=store.create_many([{'name':scheme,'environment':{'webrtc':'real','timezone':'Asia/Novosibirsk'}}])[0]
                    service.assign_proxy(pid,parse_proxy(scheme+'://example.test:1080'),ip_settings=True,webrtc_mode='protected')
                    cfg=json.loads(store.get(pid)['config']);env=cfg['environment']
                    self.assertEqual(env['timezone_mode'],env['geolocation_mode']);self.assertNotIn('webrtc',env)
                    relay={'scheme':'socks5','host':'127.0.0.1','port':12345,'auth':'none'} if scheme=='https' else None
                    self.assertIn('--force-webrtc-ip-handling-policy=disable_non_proxied_udp',browser_arguments('fixture',cfg,relay))
                    self.assertNotIn('timezone',env)
            finally:store.close()

    def test_strict_udp_rejects_http_before_changing_config(self):
        with tempfile.TemporaryDirectory() as temp:
            store=Store(temp)
            try:
                service=Profiles(store,type('Idle',(),{'idle':lambda *a:None})())
                pid=store.create_many([{'name':'unchanged'}])[0];before=store.get(pid)['config']
                with self.assertRaises(ValueError):service.assign_proxy(pid,parse_proxy('http://example.test:80'),ip_settings=True,webrtc_mode='socks5_udp')
                self.assertEqual(store.get(pid)['config'],before)
            finally:store.close()

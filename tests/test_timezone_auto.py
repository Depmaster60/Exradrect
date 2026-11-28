import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from exradrect.lifecycle import Lifecycle
from exradrect.store import Store
from exradrect.proxy_geo import effective_environment,needs_timezone_lookup
from exradrect.fingerprint_model import random_environment
from exradrect.native_persona import native_arguments
from exradrect.environment import commands


GEO={'external_ip':'8.8.8.8','environment':{'timezone':'Europe/Tallinn'}}
PROXY={'scheme':'socks5','host':'proxy.invalid','port':1081,'auth':'none'}


class TimezoneAutoTests(unittest.TestCase):
    def test_explicit_auto_manual_device_and_no_proxy(self):
        cfg={'environment':{'timezone_mode':'proxy'},'proxy':PROXY}
        self.assertTrue(needs_timezone_lookup(cfg))
        with self.assertRaises(ValueError):effective_environment(cfg)
        self.assertEqual(effective_environment(cfg,GEO)['timezone'],'Europe/Tallinn')
        cfg['proxy']=None;self.assertTrue(needs_timezone_lookup(cfg))
        with self.assertRaises(ValueError):effective_environment(cfg)
        self.assertEqual(effective_environment(cfg,GEO)['timezone'],'Europe/Tallinn')
        cfg={'environment':{'timezone':'Asia/Novosibirsk'},'proxy':PROXY}
        self.assertFalse(needs_timezone_lookup(cfg));self.assertEqual(effective_environment(cfg)['timezone'],'Asia/Novosibirsk')
        cfg['environment']['timezone_mode']='device';self.assertNotIn('timezone',effective_environment(cfg))
        self.assertNotIn('Emulation.setTimezoneOverride',[method for method,_ in commands(cfg['environment'])])
        cfg['environment']['timezone_mode']='proxy'
        with self.assertRaises(ValueError):effective_environment(cfg,{'external_ip':'127.0.0.1','environment':{'timezone':'Europe/Tallinn'}})

    def test_auto_applied_before_launch_without_overwriting_saved_config(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            core=Path(temp)/'chrome.exe';core.write_bytes(b'fixture');store=Store(temp)
            try:
                pid=store.create_many([{'environment':{'timezone_mode':'proxy','cpu':4},'proxy':PROXY}])[0]
                original=store.get(pid)['config'];life=Lifecycle(store,str(core),scanner=lambda:[])
                controller=Mock();controller.process.poll.return_value=None
                with patch('exradrect.native_persona.require_native'),patch('exradrect.proxy_geo.resolve_proxy_geo',return_value=GEO) as resolve,patch('exradrect.environment_runtime.launch_environment',return_value=controller) as launch:
                    life.start(pid)
                self.assertEqual(resolve.call_args.args[0].host,'proxy.invalid')
                self.assertEqual(launch.call_args.args[3]['timezone'],'Europe/Tallinn')
                self.assertEqual(launch.call_args.kwargs['transport'],'loopback')
                self.assertEqual(store.get(pid)['config'],original)
            finally:store.close()

    def test_lookup_failure_or_stale_snapshot_never_launches(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            core=Path(temp)/'chrome.exe';core.write_bytes(b'fixture');store=Store(temp)
            try:
                pid=store.create_many([{'environment':{'timezone_mode':'proxy'},'proxy':PROXY}])[0];life=Lifecycle(store,str(core),scanner=lambda:[])
                with patch('exradrect.proxy_geo.resolve_proxy_geo',side_effect=ValueError('offline')),patch('exradrect.lifecycle.subprocess.Popen') as process,patch('exradrect.environment_runtime.launch_environment') as launch:
                    with self.assertRaises(ValueError):life.start(pid)
                    with self.assertRaises(ValueError):life.start(pid,geo_result=GEO,expected_config='stale')
                process.assert_not_called();launch.assert_not_called();self.assertEqual(store.get(pid)['state'],'stopped')
            finally:store.close()

    def test_quick_profiles_use_physical_gpu_and_proxy_timezone_mode(self):
        for _ in range(30):
            env=random_environment('159.0.8153.0',native=True)
            self.assertNotIn('gpu',env);self.assertEqual(env['timezone_mode'],'proxy')
            self.assertFalse(any('webgl-' in arg or 'webgpu-' in arg for arg in native_arguments(env)))
        self.assertIn('gpu',random_environment('159.0.8153.0',native=True,emulate_gpu=True))

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from exradrect.environment import validate_environment
from exradrect.fingerprint_model import random_environment
from exradrect.native_persona import GPU_PRESETS,capabilities,require_native,native_arguments,hashes,CORE_FILES
from tools.native_persona_patch import patch_source,WEBGL,MARKER,replace_once
from tools.verify_native_core import validate


class NativePersonaTests(unittest.TestCase):
    def test_legacy_registration_keeps_old_caps_but_cannot_enable_new_transports(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            folder=Path(temp);core=folder/'chrome.exe';registration=folder/'native-core.json'
            for name in CORE_FILES:(folder/name).write_bytes(b'fixture '+name.encode())
            old_files=hashes(core,CORE_FILES[:-1])
            registration.write_text(json.dumps({'format':1,'core':str(core.resolve()),'files':old_files,
                'capabilities':['cpu_native','canvas_rgba8','webrtc_socks5_udp']}))
            with patch('exradrect.native_persona.REGISTRATION',registration):
                self.assertEqual(capabilities(core,verify=True),{'cpu_native'})
                with self.assertRaises(ValueError):require_native(core,{'webrtc':'socks5_udp'})
    def test_constrained_generation(self):
        for _ in range(200):
            env=validate_environment(random_environment('159.0.8153.0',native=True,emulate_gpu=True))
            preset=GPU_PRESETS[env['gpu']]
            self.assertIn(env['cpu'],preset['cpu']);self.assertIn(env['device_memory'],preset['memory'])
            args=native_arguments(env)
            self.assertIn('--exradrect-device-memory='+str(env['device_memory']),args)

    def test_incompatible_values_rejected(self):
        for env in [{'gpu':'intel_iris_xe','device_memory':4},{'gpu':'nvidia_rtx_a1000','cpu':2},{'device_memory':3}]:
            with self.assertRaises(ValueError):validate_environment(env)

    def test_unverified_or_changed_core_fails_closed(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            folder=Path(temp);core=folder/'chrome.exe';registration=folder/'native-core.json'
            for name in CORE_FILES:(folder/name).write_bytes(b'fixture '+name.encode())
            with patch('exradrect.native_persona.REGISTRATION',registration):
                with self.assertRaises(ValueError):require_native(core,{'device_memory':8})
                report={'format':1,'core':str(core.resolve()),'files':hashes(core),'capabilities':['device_memory']}
                registration.write_text(json.dumps(report));require_native(core,{'device_memory':8})
                with self.assertRaises(ValueError):require_native(core,{'gpu':'intel_iris_xe'})
                core.write_bytes(b'changed');self.assertEqual(capabilities(core),set())
                with self.assertRaises(ValueError):require_native(core,{'device_memory':8})

    def test_native_probe_rejects_partial_and_unmodified(self):
        env={'gpu':'intel_iris_xe','device_memory':8};preset=GPU_PRESETS[env['gpu']]
        surface={'memory':8,'webgl':{'vendor':preset['vendor'],'renderer':preset['renderer']},
                 'webgl2':{'vendor':preset['vendor'],'renderer':preset['renderer']},
                 'webgpu':{'vendor':preset['webgpu_vendor'],'description':preset['description']}}
        actual={key:dict(surface) for key in ('page','worker','frame')};actual['headers']={'device-memory':'8'}
        validate(actual,env)
        actual['worker']['memory']=16
        with self.assertRaises(ValueError):validate(actual,env)
        actual['worker']['memory']=8;actual['headers']['device-memory']='16'
        with self.assertRaises(ValueError):validate(actual,env)
        actual['headers']={};actual['page']['webgpu']=None
        with self.assertRaises(ValueError):validate(actual,env)

    def test_patch_anchor_fails_closed(self):
        with self.assertRaises(ValueError):patch_source(WEBGL,'unsupported source revision')
        with self.assertRaises(ValueError):replace_once('same same','same','new')
        self.assertEqual(patch_source(WEBGL,MARKER),MARKER)

    def test_observation_flags_disagreement(self):
        from exradrect.observations import compare
        checks=compare({'device_memory':4,'gpu':'intel_iris_xe'},{'memory':8,'webgl':None,'webgpu':None})
        self.assertTrue(checks);self.assertTrue(all(not item['matches'] for item in checks))


if __name__=='__main__':unittest.main()

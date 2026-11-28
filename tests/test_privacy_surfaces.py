import copy
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from exradrect.environment import validate_environment
from exradrect.native_persona import native_arguments,required,register_verified,capabilities,hashes,CORE_FILES
from tools.verify_privacy_core import validate


def cases_fixture():
    def audio(value):
        one={'hash':value,'copyHash':value,'repeatHash':value,'finite':True,'eventSameBuffer':True,
             'userBufferUnchanged':True,'nonzero':8192,'length':8192,'sampleRate':44100}
        return {'first':one,'second':dict(one),'silence':{**one,'nonzero':0}}
    voice={'name':'Installed Test Voice','uri':'Installed Test Voice','lang':'en-US','local':True,'default':True}
    baseline={'audio':audio('baseline'),'fonts':{'Arial':True,'Wingdings':True},'voices':[voice]}
    chosen={'audio':audio('a'),'fonts':{'Arial':True,'Wingdings':False,'Ink Free':False},'voices':[voice]}
    result={name:{'page':copy.deepcopy(value),'frame':copy.deepcopy(value)} for name,value in [
        ('baseline',baseline),('seed_a',chosen),('seed_a_restart',chosen),('seed_b',{**chosen,'audio':audio('b')}),('empty_voice',{'voices':[]})]}
    result['synthetic']={'page':{'capture':[{'kind':'video','label':'fake_device_0','settings':{'deviceId':'v'}},
        {'kind':'audio','label':'Fake Audio Input','settings':{'deviceId':'a'}}],
        'devices':[{'kind':'videoinput','deviceId':'v'},{'kind':'audioinput','deviceId':'a'}]}}
    return result


class PrivacySurfaces(unittest.TestCase):
    def test_navigation_error_is_reported(self):
        from exradrect.environment_runtime import EnvironmentBrowser
        browser=EnvironmentBrowser.__new__(EnvironmentBrowser)
        browser.error=None;browser.sessions={'target':'session'};browser.session_condition=threading.Condition()
        browser.protocol=SimpleNamespace(call=lambda method,*args:{'targetId':'target'} if method=='Target.createTarget' else {'errorText':'net::ERR_PROXY_CONNECTION_FAILED'})
        with self.assertRaisesRegex(RuntimeError,'ERR_PROXY_CONNECTION_FAILED'):browser.open_url('https://pixelscan.net/')

    def test_validation_and_arguments(self):
        env=validate_environment({'audio_noise':True,'privacy_seed':'a'*32,'voice_language':'ru','font_policy':'windows-core','media':'synthetic'})
        args=native_arguments(env)
        self.assertIn('--use-fake-device-for-media-stream',args)
        self.assertNotIn('--use-fake-ui-for-media-stream',args)
        self.assertNotIn('--no-sandbox',args)
        self.assertEqual(required(env),{'audio_offline_noise','voices_filtered','fonts_allowlist','media_synthetic'})
        for bad in [{'audio_noise':True},{'voice_language':'en'},{'audio_noise':1},{'voice_language':'en-US','privacy_seed':'a'*32},
                    {'privacy_seed':'--no-sandbox'},{'font_policy':'macos'},{'media':'physical-unrestricted'}]:
            with self.assertRaises(ValueError):validate_environment(bad)

    def test_probe_negative_controls(self):
        cases=cases_fixture();passed,failures=validate(cases,'en');self.assertEqual(len(passed),4);self.assertFalse(failures)
        variants=[('audio_offline_noise',lambda c:c['seed_a']['page']['audio']['first'].update(copyHash='different')),
                  ('audio_offline_noise',lambda c:c['seed_a']['page']['audio']['silence'].update(nonzero=1)),
                  ('fonts_allowlist',lambda c:c['seed_a']['frame']['fonts'].update(Wingdings=True)),
                  ('voices_filtered',lambda c:c['empty_voice']['page'].update(voices=[{'name':'fabricated','lang':'zz'}])),
                  ('media_synthetic',lambda c:c['synthetic']['page']['capture'][0].update(label='Physical USB Camera'))]
        for capability,change in variants:
            with self.subTest(capability=capability):
                changed=copy.deepcopy(cases);change(changed);passed,failures=validate(changed,'en')
                self.assertNotIn(capability,passed);self.assertIn(capability,failures)

    def test_registration_retains_only_same_core_evidence(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            folder=Path(temp);registration=folder/'registration.json';core=folder/'chrome.exe'
            for name in CORE_FILES:(folder/name).write_bytes(name.encode())
            report={'format':1,'core':str(core.resolve()),'files':hashes(core),'capabilities':['device_memory']}
            with patch('exradrect.native_persona.REGISTRATION',registration):
                register_verified(report,'memory_gpu')
                register_verified({**report,'capabilities':['voices_filtered']},'privacy')
                self.assertEqual(capabilities(core,verify=True),{'device_memory','voices_filtered'})
                (folder/'blink_platform.dll').write_bytes(b'updated')
                self.assertFalse(capabilities(core))
                register_verified({**report,'files':hashes(core),'capabilities':['fonts_allowlist']},'privacy')
                self.assertEqual(capabilities(core,verify=True),{'fonts_allowlist'})


if __name__=='__main__':unittest.main()

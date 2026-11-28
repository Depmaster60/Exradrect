import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from exradrect.fingerprint_model import random_environment,ua_override,user_agent
from exradrect.environment import validate_environment,prepare_languages,commands
from exradrect.fingerprint_summary import summary_rows
from exradrect.store import Store
from exradrect.observations import measure,latest


class FingerprintTests(unittest.TestCase):
    def test_generated_profiles_keep_real_screen_unless_explicitly_requested(self):
        from exradrect.model import browser_arguments
        env=random_environment('159.0.8153.0',native=True)
        self.assertNotIn('screen',env)
        self.assertNotIn('Emulation.setDeviceMetricsOverride',[method for method,_ in commands(env)])
        self.assertFalse(any(arg.startswith('--window-size=') for arg in browser_arguments('fixture',{'environment':env})))
        manual=random_environment('159.0.8153.0',emulate_screen=True)
        self.assertIn('screen',manual)
        self.assertIn('Emulation.setDeviceMetricsOverride',[method for method,_ in commands(manual)])

    def test_wrong_or_unloaded_diagnostic_page_is_not_cached(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            store=Store(temp)
            try:
                pid=store.create_many([{'name':'QA'}])[0];controller=Mock(error=None)
                controller.check_url.return_value='file:///diagnostic.html#expected'
                controller.open_page.return_value={'sessionId':'new_session'}
                controller.protocol.call.return_value={'result':{'value':json.dumps({'ready':True,'url':'about:blank'})}}
                with patch('exradrect.observations.time.monotonic',side_effect=[0,20]):
                    with self.assertRaisesRegex(ValueError,'загрузку'):measure(store,pid,controller)
                self.assertIsNone(latest(store,pid,json.loads(store.get(pid)['config'])))
            finally:store.close()

    def test_generated_presets_have_unique_seeds_and_valid_values(self):
        values=[random_environment('159.0.8153.0') for _ in range(30)]
        self.assertEqual(len({v['identity']['seed'] for v in values}),30)
        for env in values:
            self.assertEqual(validate_environment(env),env)
            self.assertIn(env['cpu'],[4,8,12,16])
            self.assertEqual(env['identity']['browser_major'],159)
            self.assertNotIn('webgl',env)

    def test_ua_ch_and_kernel_version_are_consistent(self):
        env=random_environment('159.0.8153.0');env['languages']=['en-US','en']
        params=ua_override(env,{'product':'Chrome/159.0.8153.0'})
        self.assertIn('Chrome/159.0.0.0',params['userAgent'])
        metadata=params['userAgentMetadata']
        self.assertEqual(metadata['brands'][0]['version'],'159')
        self.assertEqual(metadata['fullVersionList'][0]['version'],'159.0.8153.0')
        self.assertEqual(metadata['platform'],'Windows');self.assertEqual(metadata['bitness'],'64')
        self.assertEqual(params['acceptLanguage'],'en-US,en')
        with self.assertRaises(ValueError):ua_override(env,{'product':'Chrome/160.0.0.0'})

    def test_dnt_preserves_and_restores_existing_settings(self):
        for original in ({},{'enable_do_not_track':False,'other':42}):
            with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
                path=Path(temp)/'Default';path.mkdir();prefs=path/'Preferences';prefs.write_text(json.dumps(original))
                prepare_languages(temp,{'dnt':True})
                self.assertTrue(json.loads(prefs.read_text())['enable_do_not_track'])
                prepare_languages(temp,{})
                self.assertEqual(json.loads(prefs.read_text()),original)

    def test_geolocation_units_and_invalid_values(self):
        env={'geolocation':{'latitude':55,'longitude':82,'accuracy':100}}
        self.assertIn(('Emulation.setGeolocationOverride',env['geolocation']),commands(env))
        for bad in ({'latitude':91,'longitude':0,'accuracy':1},{'latitude':0,'longitude':0,'accuracy':-1}):
            with self.assertRaises(ValueError):validate_environment({'geolocation':bad})

    def test_observations_are_invalidated_when_config_changes(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            store=Store(temp)
            try:
                env=random_environment('159.0.8153.0');pid=store.create_many([{'name':'QA','environment':env}])[0]
                controller=Mock(error=None);controller.sessions={'page':'session'}
                controller.check_url.return_value='file:///diagnostic.html#fixture'
                controller.open_page.return_value={'targetId':'fresh','sessionId':'fresh_session'}
                controller.protocol.call.side_effect=[{'result':{'value':json.dumps({'ready':True,'url':controller.check_url()})}},
                    {'result':{'value':json.dumps({'cpu':env['cpu'],'memory':8,'ua':'measured'})}}]
                report=measure(store,pid,controller);cfg=json.loads(store.get(pid)['config'])
                evaluations=[call for call in controller.protocol.call.call_args_list if call.args[0]=='Runtime.evaluate']
                self.assertEqual(evaluations[-1].args[2],'fresh_session')
                controller.open_page.assert_called_once_with(controller.check_url())
                self.assertIsNotNone(latest(store,pid,cfg));self.assertEqual(report['observed']['memory'],8)
                rows=dict(summary_rows(pid,cfg,env,report));self.assertEqual(rows['Память'],'8 ГБ · реальная')
                cfg['environment']['cpu']=32
                self.assertIsNone(latest(store,pid,cfg))
                self.assertEqual(dict(summary_rows(pid,cfg,cfg['environment']))['WebGL инфо'],'Реальный · ещё не измерен')
            finally:store.close()

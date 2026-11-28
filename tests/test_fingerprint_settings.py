import copy
import unittest
from unittest.mock import Mock
from exradrect.environment import validate_environment
from exradrect.model import browser_arguments
from exradrect.proxy_geo import effective_environment,needs_timezone_lookup,parse_geo
from exradrect.observations import compare
from exradrect.environment_runtime import EnvironmentBrowser
from tests.test_environment import instant_protocol


class FingerprintSettingsTests(unittest.TestCase):
    def test_launch_controls_and_argument_allowlist(self):
        env={'ui_language':'en-US','webgpu_mode':'disabled','hardware_acceleration':False,
             'extra_args':['--mute-audio','--disable-notifications']}
        args=browser_arguments('fixture',{'environment':env})
        for arg in ['--lang=en-US','--disable-blink-features=WebGPU','--disable-gpu','--mute-audio']:
            self.assertIn(arg,args)
        for arg in ['--ignore-certificate-errors','--proxy-server=attacker:80','--remote-debugging-port=9222','--no-sandbox']:
            with self.subTest(arg=arg),self.assertRaises(ValueError):
                validate_environment({'extra_args':[arg]})

    def test_ip_modes_use_one_result_without_mutating_saved_configuration(self):
        cfg={'proxy':{'scheme':'socks5','host':'proxy.invalid','port':1080,'auth':'none'},
             'environment':{'timezone':'Europe/London','languages_mode':'proxy','geolocation_mode':'proxy'}}
        original=copy.deepcopy(cfg)
        self.assertTrue(needs_timezone_lookup(cfg))
        with self.assertRaises(ValueError):effective_environment(cfg)
        result=parse_geo({'success':True,'ip':'8.8.8.8','country_code':'US',
                          'timezone':{'id':'America/Los_Angeles'},'latitude':37.4,'longitude':-122.1})
        env=effective_environment(cfg,result)
        self.assertEqual(env['timezone'],'Europe/London')
        self.assertEqual(env['languages'],['en-US','en'])
        self.assertEqual(env['geolocation'],result['geolocation'])
        self.assertEqual(cfg,original)
        cfg['proxy']=None
        with self.assertRaises(ValueError):effective_environment(cfg)
        env=effective_environment(cfg,result)
        self.assertEqual(env['languages'],['en-US','en']);self.assertEqual(env['geolocation'],result['geolocation'])

    def test_geolocation_permissions_are_set_before_autoattach(self):
        for env,setting in [({'geolocation_permission':'ask'},'prompt'),
                            ({'geolocation_permission':'allow'},'granted'),
                            ({'geolocation_mode':'blocked','geolocation_permission':'allow'},'denied')]:
            protocol=instant_protocol();protocol.call.return_value={}
            controller=EnvironmentBrowser(Mock(),protocol,env)
            controller.ready.set()
            try:
                controller.initialize([])
                calls=protocol.call.call_args_list
                permission=next(i for i,c in enumerate(calls) if c.args[0]=='Browser.setPermission')
                attach=next(i for i,c in enumerate(calls) if c.args[0]=='Target.setAutoAttach')
                self.assertLess(permission,attach)
                self.assertEqual(calls[permission].args[1]['setting'],setting)
            finally:controller.close()

    def test_real_webgpu_is_not_compared_against_custom_metadata(self):
        checks=compare({'gpu':'intel_iris_xe','webgpu_mode':'real'},{})
        self.assertFalse(any(c['field'].startswith('webgpu') for c in checks))
        self.assertTrue(compare({'webgpu_mode':'disabled'},{'webgpu':None})[0]['matches'])


if __name__=='__main__':unittest.main()

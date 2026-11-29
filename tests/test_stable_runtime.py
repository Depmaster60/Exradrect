import json
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import Mock,patch
from exradrect.dashboard import App
from exradrect.environment_runtime import EnvironmentBrowser,ProtocolCommandError,launch_environment
from exradrect.proxy_geo import effective_environment,needs_timezone_lookup
from tests.test_environment import instant_protocol


class StableRuntimeTests(unittest.TestCase):
    def test_device_mode_does_not_start_network_or_diagnostics(self):
        cfg={'environment':{'timezone_mode':'device','languages_mode':'device'},'proxy':None}
        self.assertFalse(needs_timezone_lookup(cfg))
        env=effective_environment(cfg)
        self.assertNotIn('timezone',env);self.assertNotIn('languages',env)
        app=SimpleNamespace(store=Mock(),life=Mock(),root=Mock(),check_fingerprint=Mock(),manager=Mock())
        app.store.get.return_value={'config':json.dumps(cfg)}
        with patch('exradrect.proxy_geo.resolve_connection_geo') as network:
            App.launch_profile(app,'fixture')
        network.assert_not_called();app.root.after.assert_not_called();app.check_fingerprint.assert_not_called()
        app.life.start.assert_called_once_with('fixture')

    def test_normal_window_filters_out_worker_pauses(self):
        protocol=instant_protocol();controller=EnvironmentBrowser(Mock(),protocol,{},observe_workers=False)
        def call(method,*args,**kwargs):
            if method=='Target.setAutoAttach' and not kwargs.get('session'):
                protocol.events.put({'method':'Target.attachedToTarget','params':{'sessionId':'page','targetInfo':{'type':'page','targetId':'page'}}})
            return {}
        protocol.call.side_effect=call
        try:
            controller.initialize([])
            for entry in protocol.call.call_args_list:
                if entry.args[0]=='Target.setAutoAttach':
                    kinds={item.get('type') for item in entry.args[1]['filter']}
                    self.assertFalse(kinds & {'worker','shared_worker','service_worker'})
            self.assertTrue(controller.initialized)
        finally:protocol.events.put(None)

    def test_failed_new_target_does_not_close_existing_browser(self):
        protocol=instant_protocol();failed=threading.Event()
        def call(method,*args,**kwargs):
            if method=='Emulation.setTimezoneOverride' and kwargs.get('session')=='bad':
                raise ProtocolCommandError(method,-32000,'fixture rejection')
            if method=='Target.closeTarget':failed.set()
            return {}
        protocol.call.side_effect=call
        controller=EnvironmentBrowser(Mock(),protocol,{'timezone':'Europe/London'},observe_workers=False)
        try:
            controller.sessions['existing']='good';controller.initialized=True
            protocol.events.put({'method':'Target.attachedToTarget','params':{'sessionId':'bad','targetInfo':{'type':'page','targetId':'bad-target'}}})
            self.assertTrue(failed.wait(2))
            self.assertIsNone(controller.error);self.assertEqual(controller.sessions['existing'],'good')
            self.assertIn('bad-target',controller.target_errors)
            self.assertNotIn('Browser.close',[entry.args[0] for entry in protocol.call.call_args_list])
        finally:protocol.events.put(None)

    def test_launch_has_no_per_profile_http_server_or_proxy_exception(self):
        args=['--proxy-server=socks5://proxy.invalid:1080','--proxy-bypass-list=<-loopback>']
        with patch('exradrect.environment_runtime.launch_loopback_environment',return_value=Mock()) as launch,patch('exradrect.diagnostic.serve') as server:
            launch_environment('fixture',args,[],{},transport='loopback')
        server.assert_not_called();self.assertEqual(launch.call_args.args[1],args)


if __name__=='__main__':unittest.main()

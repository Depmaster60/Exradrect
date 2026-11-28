import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
import queue
import threading
from exradrect.environment import validate_environment,prepare_languages,commands


class WebRtcPolicyPreferencesTests(unittest.TestCase):
    def test_persists_protected_and_real_policy_without_replacing_other_preferences(self):
        from exradrect.environment import prepare_webrtc_policy

        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            prepare_webrtc_policy(directory, {})
            preferences = directory/'Default'/'Preferences'
            data = json.loads(preferences.read_text(encoding='utf-8'))
            self.assertEqual(data['webrtc']['ip_handling_policy'], 'disable_non_proxied_udp')
            data['intl'] = {'accept_languages': 'ru'}
            preferences.write_text(json.dumps(data), encoding='utf-8')
            prepare_webrtc_policy(directory, {'webrtc': 'real'})
            data = json.loads(preferences.read_text(encoding='utf-8'))
            self.assertEqual(data['webrtc']['ip_handling_policy'], 'default')
            self.assertEqual(data['intl']['accept_languages'], 'ru')
from exradrect.model import validate,browser_arguments
from exradrect.store import Store
from exradrect.lifecycle import Lifecycle
from exradrect.environment_runtime import EnvironmentBrowser,ProtocolCommandError


ENV={'languages':['en-GB','en'],'timezone':'Europe/London','cpu':8,
     'screen':{'width':1920,'height':1080,'scale':1}}


def instant_protocol():
    protocol=Mock();protocol.events=queue.Queue()
    def begin(method,params=None,session=None,**kwargs):
        try:result=protocol.call(method,params,session=session);error=None
        except RuntimeError as exc:result=None;error=exc
        protocol.events.put({'method':'fixture.reply'})
        return SimpleNamespace(method=method,result=result,error=error)
    def poll(request):
        if request.error:raise request.error
        return True,request.result
    protocol.begin_call.side_effect=begin;protocol.poll.side_effect=poll
    return protocol


class EnvironmentTests(unittest.TestCase):
    def test_native_workers_resume_without_emulation_commands(self):
        protocol=instant_protocol()
        from exradrect.fingerprint_model import random_environment
        env={'cpu':4,'identity':random_environment('159.0.8153.0')['identity']}
        controller=EnvironmentBrowser(Mock(),protocol,env,native_fields=('cpu','identity'))
        def call(method,*args,**kwargs):
            if method=='Browser.getVersion':return {'product':'Chrome/159.0.8153.0'}
            if method=='Target.setAutoAttach' and not kwargs.get('session'):
                for kind in ('worker','shared_worker','service_worker','iframe','page'):
                    protocol.events.put({'method':'Target.attachedToTarget','params':{
                        'sessionId':kind,'waitingForDebugger':True,'targetInfo':{'type':kind,'targetId':kind}}})
            return {}
        protocol.call.side_effect=call
        try:
            controller.initialize([])
            calls=protocol.call.call_args_list
            self.assertFalse(any(c.args[0].startswith('Emulation.') for c in calls))
            for kind in ('worker','shared_worker','service_worker'):
                methods=[c.args[0] for c in calls if c.kwargs.get('session')==kind]
                self.assertEqual(methods,['Runtime.runIfWaitingForDebugger'])
            self.assertIsNone(controller.error)
        finally:protocol.events.put(None)

    def test_navigation_waits_for_configuration_ack(self):
        protocol=instant_protocol();started=threading.Event();release=threading.Event();result=[]
        original_begin=protocol.begin_call.side_effect;original_poll=protocol.poll.side_effect
        def begin(method,*args,**kwargs):
            request=original_begin(method,*args,**kwargs)
            if method=='Emulation.setHardwareConcurrencyOverride':started.set()
            return request
        def poll(request):
            if request.method=='Emulation.setHardwareConcurrencyOverride' and not release.is_set():return False,None
            return original_poll(request)
        protocol.begin_call.side_effect=begin;protocol.poll.side_effect=poll
        controller=EnvironmentBrowser(Mock(),protocol,{'cpu':4})
        def call(method,*args,**kwargs):
            if method=='Target.createTarget':
                protocol.events.put({'method':'Target.attachedToTarget','params':{'sessionId':'session','waitingForDebugger':True,'targetInfo':{'type':'page','targetId':'target'}}})
                return {'targetId':'target'}
            return {}
        protocol.call.side_effect=call
        def navigate():
            try:result.append(controller.open_page('https://example.invalid/'))
            except Exception as error:result.append(error)
        task=threading.Thread(target=navigate,daemon=True);task.start()
        self.assertTrue(started.wait(2));self.assertFalse(controller.ready.is_set())
        self.assertNotIn('Page.navigate',[call.args[0] for call in protocol.call.call_args_list])
        release.set();task.join(2)
        self.assertFalse(task.is_alive());self.assertEqual(result[0]['sessionId'],'session')
        self.assertTrue(controller.ready.is_set());protocol.events.put(None)

    def test_running_worker_is_not_resumed_again(self):
        protocol=instant_protocol();controller=EnvironmentBrowser(Mock(),protocol,{})
        protocol.events.put({'method':'Target.attachedToTarget','params':{'sessionId':'running_worker','waitingForDebugger':False,'targetInfo':{'type':'service_worker','targetId':'running'}}})
        protocol.events.put({'method':'Target.attachedToTarget','params':{'sessionId':'page','waitingForDebugger':True,'targetInfo':{'type':'page','targetId':'page'}}})
        self.assertTrue(controller.ready.wait(2))
        calls=[call for call in protocol.call.call_args_list if call.kwargs.get('session')=='running_worker']
        self.assertEqual(calls,[]);self.assertIsNone(controller.error);protocol.events.put(None)

    def test_worker_ending_during_resume_does_not_close_other_pages(self):
        protocol=instant_protocol()
        def call(method,*args,**kwargs):
            if method=='Runtime.runIfWaitingForDebugger' and kwargs.get('session')=='ended_worker':
                raise ProtocolCommandError(method,-32001,'Session with given id not found.')
            return {}
        protocol.call.side_effect=call;controller=EnvironmentBrowser(Mock(),protocol,{})
        protocol.events.put({'method':'Target.attachedToTarget','params':{'sessionId':'ended_worker','targetInfo':{'type':'worker','targetId':'ended'}}})
        protocol.events.put({'method':'Target.attachedToTarget','params':{'sessionId':'live_page','targetInfo':{'type':'page','targetId':'live'}}})
        self.assertTrue(controller.ready.wait(2));self.assertIsNone(controller.error)
        self.assertEqual(controller.sessions,{'live':'live_page'})
        self.assertNotIn('Browser.close',[call.args[0] for call in protocol.call.call_args_list])
        protocol.events.put(None)

    def test_detached_page_is_removed_from_session_inventory(self):
        protocol=instant_protocol()
        controller=EnvironmentBrowser(Mock(),protocol,{})
        protocol.events.put({'method':'Target.attachedToTarget','params':{'sessionId':'closed_session','targetInfo':{'type':'page','targetId':'closed_page'}}})
        self.assertTrue(controller.ready.wait(2));self.assertIn('closed_page',controller.sessions)
        protocol.events.put({'method':'Target.detachedFromTarget','params':{'sessionId':'closed_session'}})
        with controller.session_condition:
            self.assertTrue(controller.session_condition.wait_for(lambda:'closed_page' not in controller.sessions,timeout=2))
        self.assertIsNone(controller.error);protocol.events.put(None)

    def test_validation_rejects_unknown_or_injected_settings(self):
        for env in ({'canvas':'noise'},{'cpu':True},{'cpu':0},{'timezone':'Europe/London\r\nflag'},
                    {'languages':['en-US','en-US']},{'languages':['en;--no-sandbox']},
                    {'screen':{'width':1920,'height':1080,'scale':float('nan')}},
                    {'screen':{'width':True,'height':1080,'scale':1}}):
            with self.subTest(env=env),self.assertRaises(ValueError): validate({'environment':env})
        self.assertEqual(validate_environment({}),{})
        self.assertEqual(validate({'environment':ENV})['environment'],ENV)

    def test_native_args_have_no_debugging_or_ua_override(self):
        args=browser_arguments('profile',{'environment':ENV})
        self.assertIn('--lang=en-GB',args)
        self.assertIn('--window-size=1280,800',args)
        self.assertFalse(any('user-agent' in value or 'no-sandbox' in value or 'remote-debugging-port' in value for value in args))

    def test_prefs_merge_restore_and_repeat(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            folder=Path(temp)/'Default'; folder.mkdir(); prefs=folder/'Preferences'
            original={'intl':{'accept_languages':'ru-RU,ru','unrelated':'keep'},'other':{'keep':42}}
            prefs.write_text(json.dumps(original),encoding='utf-8')
            prepare_languages(temp,ENV); prepare_languages(temp,{'languages':['de-DE','de']})
            changed=json.loads(prefs.read_text(encoding='utf-8'))
            self.assertEqual(changed['intl']['accept_languages'],'de-DE,de')
            self.assertEqual(changed['other'],{'keep':42})
            prepare_languages(temp,{})
            self.assertEqual(json.loads(prefs.read_text(encoding='utf-8')),original)
            self.assertFalse((Path(temp)/'exradrect-language-original.json').exists())

    def test_malformed_preferences_are_not_replaced(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            folder=Path(temp)/'Default';folder.mkdir();prefs=folder/'Preferences';prefs.write_text('{broken')
            with self.assertRaises(ValueError): prepare_languages(temp,ENV)
            self.assertEqual(prefs.read_text(),'{broken')

    def test_environment_persists_in_config_and_history(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            store=Store(temp)
            try:
                pid=store.create_many([{'name':'Эксперимент','environment':ENV}])[0]
                store.close(); store=Store(temp)
                self.assertEqual(json.loads(store.get(pid)['config'])['environment'],ENV)
                self.assertEqual(len(store.db.execute('SELECT * FROM history').fetchall()),1)
            finally: store.close()

    def test_lifecycle_uses_controller_only_when_required(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            store=Store(temp); core=Path(temp)/'chrome.exe';core.write_bytes(b'placeholder')
            life=Lifecycle(store,str(core),scanner=lambda:[])
            try:
                pid=store.create_many([{'name':'Эксперимент','environment':ENV}])[0]
                controller=Mock();controller.process.poll.return_value=None
                with patch('exradrect.environment_runtime.launch_environment',return_value=controller) as launch, patch('exradrect.native_persona.require_native'):
                    life.start(pid)
                self.assertIs(life.controllers[pid],controller)
                self.assertEqual(launch.call_args.kwargs['transport'],'loopback')
                args=launch.call_args.args
                self.assertEqual(args[2],['https://www.google.com/'])
                self.assertFalse(any(a.startswith('http') for a in args[1]))
                self.assertEqual(store.get(pid)['state'],'starting')
                life.open_environment_check(pid)
                controller.open_url.assert_called_once()
            finally: store.close()

    def test_controller_applies_settings_before_resuming_page(self):
        protocol=instant_protocol()
        process=Mock(); controller=EnvironmentBrowser(process,protocol,ENV)
        protocol.events.put({'method':'Target.attachedToTarget','params':{'sessionId':'s','targetInfo':{'type':'page','targetId':'t'}}})
        self.assertTrue(controller.ready.wait(2))
        methods=[call.args[0] for call in protocol.call.call_args_list]
        self.assertEqual(methods[:3],[m for m,_ in commands(ENV)])
        self.assertEqual(methods[-1],'Runtime.runIfWaitingForDebugger')
        self.assertNotIn('Emulation.setUserAgentOverride',methods)
        protocol.events.put(None)

    def test_rejected_setting_closes_browser_without_resuming(self):
        protocol=instant_protocol()
        protocol.call.side_effect=lambda method,*args,**kwargs:(_ for _ in ()).throw(RuntimeError('Rejected')) if method=='Emulation.setTimezoneOverride' else {}
        controller=EnvironmentBrowser(Mock(),protocol,ENV)
        protocol.events.put({'method':'Target.attachedToTarget','params':{'sessionId':'s','targetInfo':{'type':'page','targetId':'t'}}})
        self.assertTrue(controller.ready.wait(2))
        methods=[call.args[0] for call in protocol.call.call_args_list]
        self.assertIn('Browser.close',methods)
        self.assertNotIn('Runtime.runIfWaitingForDebugger',methods)
        self.assertIsNotNone(controller.error)

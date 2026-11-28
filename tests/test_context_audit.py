import copy
import json
import unittest
import threading
import http.client
from unittest.mock import Mock,patch
from http.server import ThreadingHTTPServer
from tools.verify_contexts import compare,CONTEXTS,Handler,audit_directory,stop_controller,AuditFailure
from exradrect.fingerprint_model import random_environment,user_agent
from exradrect.native_persona import GPU_PRESETS


class ContextAuditTests(unittest.TestCase):
    def test_locked_cleanup_preserves_collected_result(self):
        directory=Mock();directory.name='fixture-temporary-profile'
        directory.cleanup.side_effect=PermissionError(32,'fixture file in use')
        with patch('tools.verify_contexts.tempfile.TemporaryDirectory',return_value=directory),patch('tools.verify_contexts.time.sleep'),patch('builtins.print'):
            with audit_directory() as (_,warnings):result={'contexts':{'page':{'cpu':4}},'cleanup_warnings':warnings}
        self.assertEqual(result['contexts']['page']['cpu'],4)
        self.assertEqual(len(result['cleanup_warnings']),1)
        self.assertEqual(directory.cleanup.call_count,8)

    def test_locked_cleanup_does_not_replace_original_api_failure(self):
        directory=Mock();directory.name='fixture-temporary-profile'
        directory.cleanup.side_effect=PermissionError(32,'fixture file in use')
        with patch('tools.verify_contexts.tempfile.TemporaryDirectory',return_value=directory),patch('tools.verify_contexts.time.sleep'),patch('builtins.print'):
            with self.assertRaises(AuditFailure) as caught:
                with audit_directory() as (_,warnings):raise AuditFailure('service worker original failure',{'cleanup_warnings':warnings})
        self.assertEqual(str(caught.exception),'service worker original failure')
        self.assertEqual(len(caught.exception.diagnostics['cleanup_warnings']),1)

    def test_transient_lock_is_retried(self):
        directory=Mock();directory.name='fixture-temporary-profile'
        directory.cleanup.side_effect=[PermissionError(32,'fixture lock'),None]
        with patch('tools.verify_contexts.tempfile.TemporaryDirectory',return_value=directory),patch('tools.verify_contexts.time.sleep'):
            with audit_directory() as (_,warnings):pass
        self.assertEqual(warnings,[]);self.assertEqual(directory.cleanup.call_count,2)

    def test_browser_close_error_still_waits_and_closes_protocol(self):
        controller=Mock();controller.protocol.call.side_effect=RuntimeError('channel closed');warnings=[]
        stop_controller(controller,warnings)
        controller.process.wait.assert_called_once_with(timeout=8)
        controller.close.assert_called_once()
        self.assertEqual(warnings[0]['stage'],'Browser.close')

    def test_local_server_delegates_hints_to_both_audit_origins(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
        connection=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
        try:
            connection.request('GET','/');response=connection.getresponse();response.read()
            policy=response.getheader('Permissions-Policy')
            self.assertIn('ch-ua-platform-version=',policy)
            for host in ('127.0.0.1','localhost'):self.assertIn('"http://'+host+':'+str(server.server_port)+'"',policy)
            self.assertNotIn('*',policy)
        finally:connection.close();server.shutdown();server.server_close()

    def fixture(self):
        env=random_environment('159.0.8153.0',native=True,emulate_gpu=True)
        env.update(languages=['en-GB','en'],timezone='Europe/London');env['identity']['platform']='Windows 10'
        gpu=GPU_PRESETS[env['gpu']]
        sample={'ua':user_agent(env['identity']),'cpu':env['cpu'],'memory':env['device_memory'],
                'languages':env['languages'],'timezone':env['timezone'],'webgl':{key:gpu[key] for key in ('vendor','renderer')},
                'clientHints':{'platformVersion':'10.0.0','architecture':'x86','bitness':'64','platform':'Windows'},
                'headers':{'user-agent':user_agent(env['identity']),'accept-language':'en-GB,en;q=0.9',
                           'sec-ch-ua-platform-version':json.dumps('10.0.0'),'sec-ch-ua-arch':json.dumps('x86'),'sec-ch-ua-bitness':json.dumps('64'),
                           'sec-ch-device-memory':str(env['device_memory'])}}
        return env,{'contexts':{scope:copy.deepcopy(sample) for scope in CONTEXTS},'errors':{}}

    def test_all_six_contexts_and_server_headers_are_compared(self):
        env,report=self.fixture();checks=compare(report,env)
        self.assertTrue(checks);self.assertTrue(all(check['matches'] for check in checks))
        self.assertEqual({check['context'] for check in checks},set(CONTEXTS))
        report['contexts']['shared_worker']['cpu']=127
        report['contexts']['service_worker']['headers']['user-agent']='different browser'
        report['contexts']['cross_origin_iframe']['clientHints']['platformVersion']='19.0.0'
        failed={(c['context'],c['field']) for c in compare(report,env) if not c['matches']}
        self.assertEqual(failed,{('shared_worker','cpu'),('service_worker','HTTP User-Agent'),('cross_origin_iframe','Client Hints platformVersion')})

    def test_missing_worker_cannot_count_as_pass(self):
        env,report=self.fixture();report['contexts'].pop('dedicated_worker')
        self.assertIn({'context':'dedicated_worker','field':'available','expected':True,'actual':False,'matches':False},compare(report,env))

    def test_missing_high_entropy_headers_are_visible(self):
        env,report=self.fixture();report['contexts']['page']['headers'].pop('sec-ch-ua-bitness')
        self.assertTrue(any(c['field']=='HTTP sec-ch-ua-bitness' and not c['matches'] for c in compare(report,env)))

    def test_absent_headers_need_actual_reference_and_do_not_count_as_verified(self):
        env,report=self.fixture();reference=copy.deepcopy(report)
        for name in ('dedicated_worker','shared_worker','service_worker'):
            for key in ('sec-ch-ua-platform-version','sec-ch-ua-arch','sec-ch-ua-bitness'):
                report['contexts'][name]['headers'].pop(key);reference['contexts'][name]['headers'].pop(key)
        checks=compare(report,env,reference)
        absent=[c for c in checks if c['matches'] is None]
        self.assertEqual(len(absent),9);self.assertTrue(all(c['status']=='not_emitted_in_reference' for c in absent))
        self.assertFalse(any(c['matches'] is False for c in checks))
        report['contexts']['shared_worker']['cpu']=127
        report['contexts']['service_worker']['headers']['sec-ch-ua-platform-version']='"19.0.0"'
        failed={(c['context'],c['field']) for c in compare(report,env,reference) if c['matches'] is False}
        self.assertEqual(failed,{('shared_worker','cpu'),('service_worker','HTTP sec-ch-ua-platform-version')})

    def test_failed_reference_fetch_cannot_excuse_missing_header(self):
        env,report=self.fixture();reference=copy.deepcopy(report)
        report['contexts']['dedicated_worker']['headers'].pop('sec-ch-ua-arch')
        reference['contexts']['dedicated_worker'].pop('headers');reference['contexts']['dedicated_worker']['headersError']='network error'
        checks=compare(report,env,reference)
        self.assertTrue(any(c['context']=='dedicated_worker' and c['field']=='HTTP sec-ch-ua-arch' and c['matches'] is False for c in checks))

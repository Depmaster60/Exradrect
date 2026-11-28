"""Real Windows handle inheritance against a protocol fixture, not Chromium."""
import json
import os
import sys
import time
import unittest
from exradrect.environment_runtime import launch_environment


FIXTURE=r'''
import json,os,sys,msvcrt
value=next(a.split('=',1)[1] for a in sys.argv if a.startswith('--remote-debugging-io-pipes='))
read_handle,write_handle=map(int,value.split(','))
rd=msvcrt.open_osfhandle(read_handle,os.O_RDONLY|os.O_BINARY)
wr=msvcrt.open_osfhandle(write_handle,os.O_WRONLY|os.O_BINARY)
record=[]; attached=False; buffer=b''; worker_filter=False; worker_resumed=False; worker_pending=None; batch=[]; batch_count=0
def send(value):
 data=json.dumps(value).encode()+b'\0'
 while data:
  n=os.write(wr,data);data=data[n:]
while True:
 part=os.read(rd,65536)
 if not part:break
 buffer+=part
 while b'\0' in buffer:
  raw,buffer=buffer.split(b'\0',1);msg=json.loads(raw);record.append(msg)
  result={}
  if msg['method']=='Browser.getVersion':result={'product':'Chrome/159.0.8153.0'}
  if msg['method']=='Target.setAutoAttach' and not attached:
   attached=True
   send({'method':'Target.attachedToTarget','params':{'sessionId':'fixture','targetInfo':{'type':'page','targetId':'page'}}})
  if msg['method']=='Target.setAutoAttach':
   worker_filter=any(item.get('type')=='worker' and not item.get('exclude') for item in msg['params'].get('filter',[]))
  if msg['method']=='Fixture.createWorker':
   result={'attached':worker_filter}
   if worker_filter:send({'method':'Target.attachedToTarget','params':{'sessionId':'worker_session','waitingForDebugger':True,'targetInfo':{'type':'worker','targetId':'worker'}}})
  if msg['method']=='Fixture.createDependentWorkers':
   batch_count=12
   for index in range(batch_count):
    kind=('worker','shared_worker','service_worker')[index%3]
    send({'method':'Target.attachedToTarget','params':{'sessionId':'batch_'+str(index),'waitingForDebugger':True,'targetInfo':{'type':kind,'targetId':'batch_'+str(index)}}})
  if msg['method']=='Runtime.runIfWaitingForDebugger' and msg.get('sessionId','').startswith('batch_'):
   batch.append(msg['id'])
   if len(batch)==batch_count:
    for number in reversed(batch):send({'id':number,'result':{}})
   continue
  if msg['method']=='Fixture.batchStatus':result={'received':len(batch)}
  if msg['method']=='Runtime.runIfWaitingForDebugger' and msg.get('sessionId')=='worker_session':
   worker_resumed=True
   if worker_pending is not None:
    send({'id':worker_pending,'result':{'resumed':True,'record':record}});worker_pending=None
  if msg['method']=='Fixture.workerProbe':
   if not worker_resumed:worker_pending=msg['id'];continue
   result={'resumed':True,'record':record}
  if msg['method']=='Target.createTarget':
   result={'targetId':'extra'}
   send({'method':'Target.attachedToTarget','params':{'sessionId':'extra_session','targetInfo':{'type':'page','targetId':'extra'}}})
  if msg['method']=='Runtime.evaluate':result={'result':{'value':json.dumps(record)}}
  if msg['method']=='Fixture.reject' or (msg['method']=='Emulation.setTimezoneOverride' and '--fixture-reject-timezone' in sys.argv):
   send({'id':msg['id'],'error':{'code':-32602,'message':'Invalid timezone id'}});continue
  send({'id':msg['id'],'result':result})
  if msg['method']=='Browser.close':sys.exit(0)
'''


@unittest.skipUnless(os.name=='nt','Windows inherited HANDLE transport')
class EnvironmentPipeTests(unittest.TestCase):
    def test_worker_identity_and_cpu_precede_worker_resume(self):
        from exradrect.fingerprint_model import random_environment
        env=random_environment('159.0.8153.0');env['cpu']=4;env['identity']['platform']='Windows 10'
        controller=launch_environment(sys.executable,['-u','-c',FIXTURE],[],env)
        try:
            self.assertTrue(controller.protocol.call('Fixture.createWorker',session='fixture')['attached'])
            reply=controller.protocol.call('Fixture.workerProbe',session='fixture',timeout=3)
            worker=[item for item in reply['record'] if item.get('sessionId')=='worker_session']
            self.assertEqual([item['method'] for item in worker],['Emulation.setUserAgentOverride','Emulation.setHardwareConcurrencyOverride','Runtime.runIfWaitingForDebugger'])
            self.assertEqual(worker[0]['params']['userAgentMetadata']['platformVersion'],'10.0.0')
            self.assertEqual(worker[1]['params']['hardwareConcurrency'],4)
            controller.protocol.call('Browser.close');controller.process.wait(timeout=5)
        finally:
            controller.close()
            if controller.process.poll() is None:controller.process.terminate();controller.process.wait(timeout=5)

    def test_dependent_targets_all_resume_before_any_acknowledgement(self):
        controller=launch_environment(sys.executable,['-u','-c',FIXTURE],[],{})
        try:
            controller.protocol.call('Fixture.createDependentWorkers')
            deadline=time.monotonic()+3
            while True:
                if controller.protocol.call('Fixture.batchStatus')['received']==12:break
                self.assertLess(time.monotonic(),deadline,'Dispatcher blocked waiting for a dependent target')
                time.sleep(.01)
            while True:
                resumes=[row for row in controller.protocol.history if row.get('target_type') in ('worker','shared_worker','service_worker')]
                if len(resumes)==12 and all(row['status']=='ack' for row in resumes):break
                self.assertLess(time.monotonic(),deadline,'Out-of-order resume acknowledgements were lost')
                time.sleep(.01)
            self.assertIsNone(controller.error)
            controller.protocol.call('Browser.close');controller.process.wait(timeout=5)
        finally:
            controller.close()
            if controller.process.poll() is None:controller.process.terminate();controller.process.wait(timeout=5)

    def test_backend_rejection_preserves_method_code_and_safe_history(self):
        from exradrect.environment_runtime import ProtocolCommandError
        controller=launch_environment(sys.executable,['-u','-c',FIXTURE],[],{})
        try:
            with self.assertRaises(ProtocolCommandError) as caught:
                controller.protocol.call('Fixture.reject',{'private':'DO-NOT-LOG-PARAMETERS'},session='fixture')
            self.assertEqual(caught.exception.code,-32602)
            self.assertIn('Fixture.reject',str(caught.exception));self.assertIn('Invalid timezone id',str(caught.exception))
            self.assertNotIn('DO-NOT-LOG-PARAMETERS',str(list(controller.protocol.history)))
            controller.protocol.call('Browser.close');controller.process.wait(timeout=5)
        finally:
            controller.close()
            if controller.process.poll() is None:controller.process.terminate();controller.process.wait(timeout=5)

    def test_initial_configuration_error_is_not_hidden_by_shutdown(self):
        with self.assertRaisesRegex(RuntimeError,r'Emulation\.setTimezoneOverride.*Invalid timezone id'):
            launch_environment(sys.executable,['-u','-c',FIXTURE,'--fixture-reject-timezone'],[],{'timezone':'Europe/London'})

    def test_worker_filter_and_resume_over_real_child_pipes(self):
        controller=launch_environment(sys.executable,['-u','-c',FIXTURE],[],{})
        try:
            created=controller.protocol.call('Fixture.createWorker',session='fixture')
            self.assertTrue(created['attached'],'Workers must not be excluded while waiting for debugger')
            reply=controller.protocol.call('Fixture.workerProbe',session='fixture',timeout=3)
            self.assertTrue(reply['resumed'])
            worker_calls=[item['method'] for item in reply['record'] if item.get('sessionId')=='worker_session']
            self.assertEqual(worker_calls,['Runtime.runIfWaitingForDebugger'])
            filters=[item['params']['filter'] for item in reply['record'] if item['method']=='Target.setAutoAttach']
            for entries in filters:
                for kind in ('worker','shared_worker','service_worker'):
                    self.assertIn({'type':kind},entries)
            controller.protocol.call('Browser.close');controller.process.wait(timeout=5)
        finally:
            controller.close()
            if controller.process.poll() is None:controller.process.terminate();controller.process.wait(timeout=5)

    def test_ua_and_ch_are_set_before_first_site_navigation(self):
        from exradrect.fingerprint_model import random_environment
        env=random_environment('159.0.8153.0')
        controller=launch_environment(sys.executable,['-u','-c',FIXTURE],['https://example.invalid/'],env)
        try:
            reply=controller.protocol.call('Runtime.evaluate',{'expression':'fixture'},'extra_session')
            record=json.loads(reply['result']['value'])
            navigation=next(i for i,item in enumerate(record) if item['method']=='Page.navigate')
            target=record[navigation]['sessionId']
            override=next(i for i,item in enumerate(record) if item['method']=='Emulation.setUserAgentOverride' and item.get('sessionId')==target)
            self.assertLess(override,navigation)
            self.assertEqual(record[override]['params']['userAgentMetadata']['fullVersionList'][0]['version'],'159.0.8153.0')
            creation=next(item for item in record if item['method']=='Target.createTarget')
            self.assertEqual(creation['params']['url'],'about:blank')
            controller.protocol.call('Browser.close');controller.process.wait(timeout=5)
        finally:
            controller.close()
            if controller.process.poll() is None:controller.process.terminate();controller.process.wait(timeout=5)

    def test_actual_child_pipes_deliver_settings_and_shutdown(self):
        env={'timezone':'Europe/London','cpu':4,'screen':{'width':1440,'height':900,'scale':1}}
        controller=launch_environment(sys.executable,['-u','-c',FIXTURE],['about:blank'],env)
        try:
            reply=controller.protocol.call('Runtime.evaluate',{'expression':'fixture'},'fixture')
            record=json.loads(reply['result']['value'])
            methods=[item['method'] for item in record]
            self.assertLess(methods.index('Emulation.setTimezoneOverride'),methods.index('Runtime.runIfWaitingForDebugger'))
            self.assertLess(methods.index('Emulation.setDeviceMetricsOverride'),methods.index('Target.createTarget'))
            self.assertFalse(any('remote-debugging-port' in arg for arg in controller.process.args))
            controller.protocol.call('Browser.close'); controller.process.wait(timeout=5)
            self.assertEqual(controller.process.returncode,0)
        finally:
            controller.close()
            if controller.process.poll() is None:
                controller.process.terminate(); controller.process.wait(timeout=5)

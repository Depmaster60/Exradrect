"""Audit configured identity across six contexts and their actual HTTP headers."""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from exradrect.archives import atomic_write
from exradrect.environment import prepare_languages
from exradrect.environment_runtime import launch_environment
from exradrect.fingerprint_model import random_environment,user_agent
from exradrect.model import browser_arguments
from exradrect.native_persona import REGISTRATION,require_native,GPU_PRESETS
from exradrect.platform_win import file_version

CONTEXTS=('page','dedicated_worker','shared_worker','service_worker','same_origin_iframe','cross_origin_iframe')
SCRIPT=REGISTRATION.parent/'exradrect'/'web'/'context-probe.js'


class AuditFailure(RuntimeError):
    def __init__(self,message,diagnostics):
        super().__init__(message);self.diagnostics=diagnostics


@contextmanager
def audit_directory():
    """A late child-process handle must not replace an API result or exception."""
    directory=tempfile.TemporaryDirectory(prefix='context-audit-',dir=REGISTRATION.parent)
    warnings=[]
    try:
        yield directory.name,warnings
    finally:
        for attempt in range(8):
            try:
                directory.cleanup()
                break
            except OSError as error:
                if attempt==7:
                    warnings.append({'stage':'temporary profile cleanup','path':directory.name,'error':str(error)})
                    print('[audit] cleanup deferred; temporary profile retained: '+directory.name,flush=True)
                else:time.sleep(.25)


def stop_controller(controller,warnings):
    if controller is None:return
    try:
        try:
            controller.protocol.call('Browser.close',timeout=3)
        except (RuntimeError,OSError) as error:
            warnings.append({'stage':'Browser.close','error':str(error)})
        try:controller.process.wait(timeout=8)
        except Exception:
            if controller.process.poll() is None:
                controller.process.terminate();controller.process.wait(timeout=5)
    except Exception as error:
        warnings.append({'stage':'browser shutdown','error':str(error)})
    finally:
        try:controller.close()
        except Exception as error:warnings.append({'stage':'protocol close','error':str(error)})


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_GET(self):
        route=self.path.split('?',1)[0];kind='text/javascript'
        if route=='/context-probe.js':data=SCRIPT.read_bytes()
        elif route=='/dedicated.js':data=b"importScripts('/context-probe.js');exradrectContextSample().then(v=>postMessage(v)).catch(e=>postMessage({error:String(e)}));"
        elif route=='/shared.js':data=b"importScripts('/context-probe.js');onconnect=e=>{const p=e.ports[0];exradrectContextSample().then(v=>p.postMessage(v)).catch(e=>p.postMessage({error:String(e)}));p.start()};"
        elif route=='/service.js':data=b"importScripts('/context-probe.js');oninstall=e=>e.waitUntil(skipWaiting());onmessage=e=>e.waitUntil(exradrectContextSample().then(v=>e.ports[0].postMessage(v)).catch(error=>e.ports[0].postMessage({error:String(error)})));"
        elif route=='/headers':kind='application/json';data=json.dumps({k.lower():v for k,v in self.headers.items()}).encode()
        else:
            kind='text/html';data=b'<!doctype html><title>Exradrect context audit</title><body><script src="/context-probe.js"></script>'
            if route=='/frame':
                data+=b'<script>exradrectContextSample().then(sample=>parent.postMessage({token:new URLSearchParams(location.search).get("token"),sample},new URL(document.referrer).origin)).catch(error=>parent.postMessage({token:new URLSearchParams(location.search).get("token"),error:String(error)},new URL(document.referrer).origin));</script>'
        self.send_response(200);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store')
        self.send_header('Accept-CH','Sec-CH-UA-Full-Version-List, Sec-CH-UA-Platform-Version, Sec-CH-UA-Arch, Sec-CH-UA-Bitness, Sec-CH-Device-Memory, Device-Memory')
        origins='self "http://127.0.0.1:'+str(self.server.server_port)+'" "http://localhost:'+str(self.server.server_port)+'"'
        features=('ch-ua-platform-version','ch-ua-arch','ch-ua-bitness','ch-ua-full-version-list','ch-device-memory')
        self.send_header('Permissions-Policy',', '.join(feature+'=('+origins+')' for feature in features))
        self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)


def compare(report,environment,reference=None):
    expected={key:environment[key] for key in ('languages','timezone','cpu') if key in environment}
    expected['ua']=user_agent(environment['identity']);expected['memory']=environment['device_memory']
    checks=[];contexts=report.get('contexts',{})
    def add(scope,field,want,actual):checks.append({'context':scope,'field':field,'expected':want,'actual':actual,'matches':want==actual})
    gpu=GPU_PRESETS[environment['gpu']]
    for name in CONTEXTS:
        sample=contexts.get(name)
        if not isinstance(sample,dict):add(name,'available',True,False);continue
        for key,want in expected.items():add(name,key,want,sample.get(key))
        add(name,'webgl',{'vendor':gpu['vendor'],'renderer':gpu['renderer']},sample.get('webgl'))
        hints=sample.get('clientHints') or {};version='10.0.0' if environment['identity']['platform']=='Windows 10' else '15.0.0'
        for field,want in [('platformVersion',version),('architecture','x86'),('bitness','64'),('platform','Windows')]:add(name,'Client Hints '+field,want,hints.get(field))
        headers=sample.get('headers') or {};add(name,'HTTP User-Agent',expected['ua'],headers.get('user-agent'))
        if environment.get('languages'):add(name,'HTTP Accept-Language primary',environment['languages'][0],headers.get('accept-language','').split(',')[0].split(';')[0])
        for field,want in [('sec-ch-ua-platform-version',version),('sec-ch-ua-arch','x86'),('sec-ch-ua-bitness','64')]:
            control=(reference or {}).get('contexts',{}).get(name,{})
            if field not in headers and isinstance(control.get('headers'),dict) and field not in control['headers'] and not control.get('headersError'):
                checks.append({'context':name,'field':'HTTP '+field,'expected':want,'actual':None,
                               'matches':None,'status':'not_emitted_in_reference'})
                continue
            try:actual=json.loads(headers.get(field,'null'))
            except (ValueError,TypeError):actual=headers.get(field)
            add(name,'HTTP '+field,want,actual)
        for key in ('device-memory','sec-ch-device-memory'):
            if key in headers:
                try:actual=float(headers[key])
                except ValueError:actual=headers[key]
                add(name,'HTTP '+key,environment['device_memory'],actual)
    return checks


def collect_case(core,env,server,headed,label):
    controller=None
    phase=label+': prepare temporary profile'
    with audit_directory() as (temp,cleanup_warnings):
        prepare_languages(temp,env)
        log=Path(temp)/'chromium-stderr.log';stream=log.open('wb')
        try:
            phase=label+': launch and configure Chromium';print('[audit] '+phase,flush=True)
            controller=launch_environment(str(core),browser_arguments(temp,{'environment':env})[:-1],[],env,extra_args=[] if headed else ['--headless=new'],stderr=stream)
            origin='http://127.0.0.1:'+str(server.server_port);cross='http://localhost:'+str(server.server_port)
            phase=label+': open audit page';print('[audit] '+phase,flush=True)
            session=controller.open_page(origin+'/')['sessionId'];deadline=time.monotonic()+12
            phase=label+': wait for audit script'
            while True:
                value=controller.protocol.call('Runtime.evaluate',{'expression':"typeof exradrectCollectContexts==='function'",'returnByValue':True},session)
                if value.get('result',{}).get('value') is True:break
                if time.monotonic()>deadline:raise ValueError('Context audit page did not load')
                time.sleep(.05)
            phase=label+': collect six contexts';print('[audit] '+phase,flush=True)
            reply=controller.protocol.call('Runtime.evaluate',{'expression':'exradrectCollectContexts('+json.dumps(cross)+').then(JSON.stringify)','returnByValue':True,'awaitPromise':True},session,timeout=110)
            if reply.get('exceptionDetails'):raise ValueError('Context audit failed: '+str(reply['exceptionDetails']))
            actual=json.loads(reply['result']['value'])
            actual['target_events']=list(controller.target_events)
            actual['cleanup_warnings']=cleanup_warnings
            return actual
        except (OSError,RuntimeError,ValueError,KeyError) as error:
            stream.flush()
            diagnostics={'phase':phase,'controller_error':controller.error if controller else None,
                         'browser_exit_code':controller.process.poll() if controller else None,
                         'protocol_commands':list(controller.protocol.history) if controller else [],
                         'target_events':list(controller.target_events) if controller else [],
                         'stderr_tail':log.read_bytes()[-8192:].decode('utf-8',errors='replace'),
                         'cleanup_warnings':cleanup_warnings}
            reason=diagnostics['controller_error'] or str(error)
            raise AuditFailure(reason,diagnostics) from None
        finally:
            try:
                stop_controller(controller,cleanup_warnings)
            finally:stream.close()


def verify(core,headed=False,*,candidate_core=False,platform='Windows 10',cpu=4):
    env=random_environment(file_version(str(core)),native=True)
    env.update(gpu='intel_iris_xe',device_memory=8,cpu=cpu,languages=['en-GB','en'],timezone='Europe/London')
    env['identity']['platform']=platform
    # Candidate mode is used only by the native acceptance tool in disposable
    # profiles. It must measure a newly built binary before it can register it.
    if not candidate_core:require_native(core,env)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        reference=collect_case(core,{},server,headed,'reference')
        actual=collect_case(core,env,server,headed,'configured');checks=compare(actual,env,reference)
        status='mismatch' if actual.get('errors') or any(c['matches'] is False for c in checks) else 'incomplete' if reference.get('errors') else 'pass'
        return {'format':1,'status':status,'time':time.time(),'requested':env,'observed':actual,'reference':reference,'checks':checks,
                'coverage':{'matched':sum(c['matches'] is True for c in checks),'not_emitted_in_reference':sum(c['matches'] is None for c in checks)},
                'scope':'six local contexts and observable headers; headers absent in both reference/configured are not verified; no proxy, external checker, WebGPU, media or audio acceptance'}
    finally:server.shutdown();server.server_close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',type=Path,default=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src/out/Exradrect/chrome.exe')
    parser.add_argument('--headed',action='store_true')
    parser.add_argument('--report',type=Path,default=REGISTRATION.parent/'outputs'/'context-acceptance-latest.json')
    args=parser.parse_args()
    try:report=verify(args.browser,args.headed)
    except (OSError,RuntimeError,ValueError,KeyError) as error:
        report={'format':1,'status':'blocked','time':time.time(),'error':str(error),'checks':[],
                'diagnostics':getattr(error,'diagnostics',{})}
    args.report.parent.mkdir(parents=True,exist_ok=True);atomic_write(args.report,json.dumps(report,ensure_ascii=False,indent=2).encode())
    failures=[{'context':c['context'],'field':c['field']} for c in report['checks'] if c['matches'] is False]
    absent=[{'context':c['context'],'field':c['field']} for c in report['checks'] if c['matches'] is None]
    print(json.dumps({'status':report['status'],'mismatches':failures,'error':report.get('error'),
                      'not_emitted_in_reference':absent,'phase':report.get('diagnostics',{}).get('phase'),'report':str(args.report)},ensure_ascii=False,indent=2))
    if report['status']!='pass':raise SystemExit(1)


if __name__=='__main__':main()

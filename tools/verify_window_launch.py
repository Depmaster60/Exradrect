"""Compare native navigator.webdriver in headed pipe and normal-window launches."""
import argparse
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from exradrect.archives import atomic_write
from exradrect.environment_runtime import launch_environment
from exradrect.model import browser_arguments
from exradrect.native_persona import REGISTRATION,require_native
from tools.verify_contexts import audit_directory,stop_controller
from tools.verify_native_core import Handler

EXPRESSION=r'''(async()=>{
const sample=w=>({webdriver:w.navigator.webdriver,own:Object.hasOwn(w.navigator,'webdriver'),
native_getter:Function.prototype.toString.call(Object.getOwnPropertyDescriptor(w.Navigator.prototype,'webdriver').get).includes('[native code]'),
cpu:w.navigator.hardwareConcurrency,timezone:w.Intl.DateTimeFormat().resolvedOptions().timeZone});
const page=sample(window),iframe=document.createElement('iframe');iframe.src='/frame';await new Promise((r,j)=>{iframe.onload=r;iframe.onerror=j;document.body.append(iframe)});
return JSON.stringify({page,iframe:sample(iframe.contentWindow)});})()'''


def verify(core):
    environment={'cpu':4,'timezone':'Europe/London'};require_native(core,environment)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start();cases=[]
    try:
        for transport,expected in [('pipe',True),('loopback',False)]:
            controller=None
            print('[window] headed '+transport,flush=True)
            with audit_directory() as (temp,warnings):
                try:
                    controller=launch_environment(str(core),browser_arguments(temp,{'environment':environment})[:-1],[],environment,transport=transport)
                    session=controller.open_page('http://127.0.0.1:'+str(server.server_port)+'/')['sessionId']
                    deadline=time.monotonic()+12
                    while True:
                        ready=controller.protocol.call('Runtime.evaluate',{'expression':"document.readyState==='complete' && location.protocol==='http:'",'returnByValue':True},session)
                        if ready.get('result',{}).get('value') is True:break
                        if time.monotonic()>deadline:raise ValueError('Window verification page did not load')
                        time.sleep(.05)
                    reply=controller.protocol.call('Runtime.evaluate',{'expression':EXPRESSION,'returnByValue':True,'awaitPromise':True},session,timeout=25)
                    if reply.get('exceptionDetails'):raise ValueError('Window API probe failed: '+str(reply['exceptionDetails']))
                    actual=json.loads(reply['result']['value'])
                    cases.append({'transport':transport,'actual':actual,'cleanup_warnings':warnings})
                    for scope in ('page','iframe'):
                        value=actual.get(scope,{})
                        if value.get('webdriver') is not expected:raise ValueError(transport+'/'+scope+': unexpected webdriver value')
                        if value.get('own') is not False or value.get('native_getter') is not True:raise ValueError('navigator.webdriver property changed instead of normal startup')
                        if value.get('cpu')!=4 or value.get('timezone')!='Europe/London':raise ValueError('Profile settings lost after transport change')
                finally:stop_controller(controller,warnings)
        return {'status':'pass','time':time.time(),'cases':cases,
                'scope':'headed page/iframe, native webdriver getter, CPU and timezone; no BrowserScan verdict or external anti-fraud acceptance'}
    except (OSError,RuntimeError,ValueError,KeyError) as error:
        return {'status':'blocked','time':time.time(),'error':str(error),'cases':cases}
    finally:server.shutdown();server.server_close()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',type=Path,default=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src/out/Exradrect/chrome.exe')
    p.add_argument('--report',type=Path,default=REGISTRATION.parent/'outputs/window-launch-acceptance-latest.json');args=p.parse_args()
    try:report=verify(args.browser)
    except (OSError,RuntimeError,ValueError,KeyError) as error:report={'status':'blocked','error':str(error),'cases':[]}
    args.report.parent.mkdir(parents=True,exist_ok=True);atomic_write(args.report,json.dumps(report,ensure_ascii=False,indent=2).encode())
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if report['status']!='pass':raise SystemExit(1)


if __name__=='__main__':main()

"""Register a core only after two contrasting native personas pass real API probes."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from exradrect.archives import atomic_write
from exradrect.environment_runtime import launch_environment
from exradrect.model import browser_arguments
from exradrect.native_persona import GPU_PRESETS,REGISTRATION,hashes,register_verified

PROBE=r'''async function probe(progress=()=>{}){
progress('started');
const out={memory:navigator.deviceMemory};
function glInfo(canvas,type){const gl=canvas.getContext(type);const e=gl?.getExtension('WEBGL_debug_renderer_info');return e?{vendor:gl.getParameter(e.UNMASKED_VENDOR_WEBGL),renderer:gl.getParameter(e.UNMASKED_RENDERER_WEBGL)}:null}
out.webgl=glInfo(typeof document==='undefined'?new OffscreenCanvas(8,8):document.createElement('canvas'),'webgl');
out.webgl2=glInfo(typeof document==='undefined'?new OffscreenCanvas(8,8):document.createElement('canvas'),'webgl2');
progress('webgl-complete');
let timer;try{
const a=await Promise.race([navigator.gpu?.requestAdapter(),new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('WebGPU requestAdapter timeout')),15000)})]);
out.webgpu=a?{vendor:a.info.vendor,description:a.info.description}:null;
}finally{clearTimeout(timer)}
progress('complete');return out;
}'''
EXPRESSION=PROBE+r'''(async()=>{
const page=await probe();
const code=probe.toString()+';probe(stage=>postMessage({type:"progress",stage})).then(value=>postMessage({type:"result",value})).catch(error=>postMessage({type:"error",error:String(error)}))';
const blob=URL.createObjectURL(new Blob([code],{type:'text/javascript'}));
let worker;try{worker=await new Promise((resolve,reject)=>{
const w=new Worker(blob);let stage='not-started';
const finish=(error,value)=>{clearTimeout(t);w.terminate();error?reject(error):resolve(value)};
const t=setTimeout(()=>finish(Error('worker timeout; last stage: '+stage)),25000);
w.onmessage=e=>{const data=e.data;if(data.type==='progress'){stage=data.stage;return}if(data.type==='result')finish(null,data.value);else finish(Error('worker failed at '+stage+': '+data.error))};
w.onerror=e=>finish(Error('worker error at '+stage+': '+e.message));
})}finally{URL.revokeObjectURL(blob)}
const iframe=document.createElement('iframe');const loaded=new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error('iframe load timeout')),10000);iframe.onload=()=>{clearTimeout(t);resolve()};iframe.onerror=()=>{clearTimeout(t);reject(Error('iframe load failed'))}});iframe.src='/frame';document.body.append(iframe);await loaded;
const frame=await iframe.contentWindow.eval('('+probe.toString()+')()');
return JSON.stringify({page,worker,frame,headers:await(await fetch('/headers')).json()});})()'''


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_GET(self):
        headers={key.lower():value for key,value in self.headers.items()}
        data=json.dumps(headers).encode() if self.path=='/headers' else b'<!doctype html><title>Exradrect native verification</title><body>Local API verification</body>'
        self.send_response(200);self.send_header('Content-Type','application/json' if self.path=='/headers' else 'text/html')
        self.send_header('Accept-CH','Device-Memory, Sec-CH-Device-Memory');self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)


def validate(actual,environment):
    gpu=GPU_PRESETS[environment['gpu']]
    for scope in ('page','frame','worker'):
        value=actual.get(scope,{})
        if value.get('memory')!=environment['device_memory']:raise ValueError(scope+': deviceMemory differs')
        for api in ('webgl','webgl2'):
            if value.get(api)!={'vendor':gpu['vendor'],'renderer':gpu['renderer']}:raise ValueError(scope+': '+api+' differs or unavailable')
        if value.get('webgpu')!={'vendor':gpu['webgpu_vendor'],'description':gpu['description']}:
            raise ValueError(scope+': WebGPU differs or unavailable; full GPU capability not registered')
    # Assert memory headers if the browser emits them; absence is reported separately.
    for key,value in actual.get('headers',{}).items():
        if key in ('device-memory','sec-ch-device-memory') and float(value)!=environment['device_memory']:
            raise ValueError('Device-Memory header differs from JS')


def verify(core,headed=False):
    before=hashes(core);server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start();observed=[]
    try:
        for gpu,memory in [('microsoft_basic',4),('intel_iris_xe',8)]:
            environment={'gpu':gpu,'device_memory':memory}
            with tempfile.TemporaryDirectory(prefix='exradrect-native-',dir=REGISTRATION.parent) as temp:
                args=browser_arguments(temp,{'environment':environment})[:-1]
                controller=launch_environment(str(core),args,[],{},extra_args=[] if headed else ['--headless=new'])
                try:
                    page=controller.open_page('http://127.0.0.1:'+str(server.server_port)+'/')
                    session=page['sessionId']
                    deadline=time.monotonic()+15
                    while True:
                        result=controller.protocol.call('Runtime.evaluate',{'expression':"document.readyState==='complete' && location.protocol==='http:'",'returnByValue':True},session)
                        if result.get('result',{}).get('value') is True:break
                        if time.monotonic()>deadline:raise ValueError('Local verification page did not finish loading')
                        time.sleep(.1)
                    result=controller.protocol.call('Runtime.evaluate',{'expression':EXPRESSION,'returnByValue':True,'awaitPromise':True},session,timeout=75)
                    if result.get('exceptionDetails'):raise ValueError('API probe failed: '+str(result['exceptionDetails']))
                    actual=json.loads(result['result']['value']);validate(actual,environment)
                    observed.append({'requested':environment,'actual':actual})
                finally:
                    try:
                        controller.protocol.call('Browser.close',timeout=3);controller.process.wait(timeout=8)
                    except Exception:
                        if controller.process.poll() is None:controller.process.terminate();controller.process.wait(timeout=5)
                    finally:controller.close()
        after=hashes(core)
        if before!=after:raise ValueError('Core changed during verification; registration refused')
        return {'format':1,'core':str(core.resolve()),'time':time.time(),'files':after,
                'capabilities':['device_memory','webgl_info','webgpu_info'],'observations':observed,
                'scope':'page, same-origin iframe, dedicated worker; metadata only, no GPU pixel/capability emulation'}
    finally:server.shutdown();server.server_close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',type=Path,default=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src/out/Exradrect/chrome.exe')
    parser.add_argument('--headed',action='store_true');parser.add_argument('--register',action='store_true')
    parser.add_argument('--report',type=Path,default=REGISTRATION.parent/'outputs'/'native-acceptance-latest.json')
    args=parser.parse_args()
    try:report=verify(args.browser,args.headed);report['status']='pass'
    except (OSError,RuntimeError,ValueError,KeyError) as error:
        report={'format':1,'status':'blocked','time':time.time(),'capabilities':[],'error':str(error),'scope':'No native API result obtained'}
    args.report.parent.mkdir(parents=True,exist_ok=True);atomic_write(args.report,json.dumps(report,ensure_ascii=False,indent=2).encode())
    if args.register and report['capabilities']:register_verified(report,'memory_gpu')
    print(json.dumps({'status':report['status'],'registered':args.register and bool(report['capabilities']),'capabilities':report['capabilities'],'scope':report['scope'],'error':report.get('error')},indent=2))
    if report['status']!='pass':raise SystemExit(1)


if __name__=='__main__':main()

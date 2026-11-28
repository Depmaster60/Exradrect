"""Accept native canvas only from baseline/two seeds across real API probes."""
import argparse
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from exradrect.archives import atomic_write
from exradrect.native_persona import REGISTRATION,hashes,register_verified
from tools.native_probe import evaluate,AcceptanceFailure
from tools.verify_native_core import Handler

PROBE=r'''async function canvasProbe(){
const make=()=>typeof document==='undefined'?new OffscreenCanvas(32,24):Object.assign(document.createElement('canvas'),{width:32,height:24});
const c=make(),ctx=c.getContext('2d',{willReadFrequently:true});
const input=ctx.createImageData(32,24);
for(let i=0;i<input.data.length;i+=4){input.data[i]=37+(i/4)%97;input.data[i+1]=89+(i/4)%101;input.data[i+2]=173-(i/4)%67;input.data[i+3]=255}
const original=new Uint8Array(input.data);ctx.putImageData(input,0,0);
const read=()=>ctx.getImageData(0,0,32,24).data;
const data=read(),again=read();let changed=0,max_delta=0;
for(let i=0;i<data.length;i++){const delta=Math.abs(data[i]-original[i]);if(delta)changed++;max_delta=Math.max(max_delta,delta)}
const eq=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
const crop=ctx.getImageData(5,7,9,6).data;let crop_equal=true;
for(let y=0;y<6;y++)for(let x=0;x<9;x++)for(let z=0;z<4;z++)if(crop[(y*9+x)*4+z]!==data[((y+7)*32+x+5)*4+z])crop_equal=false;
const blob=c.convertToBlob?await c.convertToBlob({type:'image/png'}):await new Promise(r=>c.toBlob(r,'image/png'));
const decoded=await createImageBitmap(blob),copy=make();copy.getContext('2d').drawImage(decoded,0,0);decoded.close();
const png=copy.getContext('2d').getImageData(0,0,32,24).data;
let dataurl_equal=true;if(c.toDataURL){const b=await(await fetch(c.toDataURL('image/png'))).blob();const image=await createImageBitmap(b);const other=make();other.getContext('2d').drawImage(image,0,0);image.close();dataurl_equal=eq(data,other.getContext('2d').getImageData(0,0,32,24).data)}
const blank=make(),blankctx=blank.getContext('2d');const transparent_unchanged=blankctx.getImageData(0,0,32,24).data.every(v=>v===0);
blankctx.fillStyle='rgb(101,101,101)';blankctx.fillRect(0,0,32,24);const gray=blankctx.getImageData(0,0,32,24).data;const gray_unchanged=gray.every((v,i)=>v===(i%4===3?255:101));
const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new Uint8Array(data)))).map(v=>v.toString(16).padStart(2,'0')).join('');
return {hash,changed,max_delta,repeat: eq(data,again),crop_equal,export_equal:eq(data,png),dataurl_equal,raw_unchanged:eq(input.data,original),transparent_unchanged,gray_unchanged};
}'''
EXPRESSION=PROBE+r'''(async()=>{
const page=await canvasProbe();const frame=document.createElement('iframe');frame.src='/frame';await new Promise((r,j)=>{frame.onload=r;frame.onerror=j;document.body.append(frame)});
const iframe=await frame.contentWindow.eval('('+canvasProbe.toString()+')()');
const url=URL.createObjectURL(new Blob([canvasProbe.toString()+';canvasProbe().then(v=>postMessage({value:v})).catch(e=>postMessage({error:String(e)}))'],{type:'text/javascript'}));
let worker;try{worker=await new Promise((r,j)=>{const w=new Worker(url);const t=setTimeout(()=>{w.terminate();j(Error('canvas worker timeout'))},15000);w.onmessage=e=>{clearTimeout(t);w.terminate();e.data.error?j(Error(e.data.error)):r(e.data.value)};w.onerror=e=>{clearTimeout(t);w.terminate();j(Error(e.message))}})}finally{URL.revokeObjectURL(url)}
return JSON.stringify({page,iframe,worker});})()'''


def validate_cases(cases):
    if len(cases)!=4:raise ValueError('Canvas needs baseline, repeated seed and second seed')
    for index,case in enumerate(cases):
        for scope in ('page','iframe','worker'):
            result=case['actual'].get(scope,{})
            for check in ('repeat','crop_equal','export_equal','dataurl_equal','raw_unchanged','transparent_unchanged','gray_unchanged'):
                if result.get(check) is not True:raise ValueError(scope+': canvas '+check+' failed')
            if not isinstance(result.get('max_delta'),int) or result['max_delta']>1:raise ValueError(scope+': excessive canvas pixel change')
            if index and result.get('changed',0)<=0:raise ValueError(scope+': native canvas did not change pixels')
        hashes_by_scope={case['actual'][scope]['hash'] for scope in ('page','iframe','worker')}
        if len(hashes_by_scope)!=1:raise ValueError('Canvas hashes disagree across contexts')
    get=lambda i:cases[i]['actual']['page']['hash']
    if get(1)!=get(2) or get(1)==get(0) or get(1)==get(3) or get(3)==get(0):raise ValueError('Canvas seed isolation/stability failed')


def verify(core,headed=False):
    before=hashes(core);server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start();cases=[]
    try:
        for label,seed in [('baseline',None),('seed-a','1'*32),('seed-a-repeat','1'*32),('seed-b','2'*32)]:
            env={'canvas_noise':True,'privacy_seed':seed} if seed else {}
            print('[canvas] '+label,flush=True)
            cases.append({'case':label,'actual':evaluate(core,env,'http://127.0.0.1:'+str(server.server_port)+'/',EXPRESSION,headed)})
        validate_cases(cases);after=hashes(core)
        if after!=before:raise ValueError('Core changed during canvas verification')
        return {'format':1,'status':'pass','core':str(core.resolve()),'time':time.time(),'files':after,'capabilities':['canvas_rgba8'],'cases':cases,
                'scope':'opaque non-grayscale RGBA8/BGRA8 2D readback, crop and PNG export, page/iframe/Offscreen worker; no float/HDR, WebGL readPixels or checker acceptance'}
    except (OSError,RuntimeError,ValueError,KeyError) as error:raise AcceptanceFailure(str(error),cases) from None
    finally:server.shutdown();server.server_close()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',type=Path,default=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src/out/Exradrect/chrome.exe')
    p.add_argument('--headed',action='store_true');p.add_argument('--register',action='store_true');p.add_argument('--report',type=Path,default=REGISTRATION.parent/'outputs/canvas-acceptance-latest.json');args=p.parse_args()
    try:report=verify(args.browser,args.headed)
    except (OSError,RuntimeError,ValueError,KeyError) as error:report={'status':'blocked','capabilities':[],'error':str(error),'cases':getattr(error,'cases',[])}
    args.report.parent.mkdir(parents=True,exist_ok=True);atomic_write(args.report,json.dumps(report,ensure_ascii=False,indent=2).encode())
    if args.register and report['status']=='pass':register_verified({k:v for k,v in report.items() if k!='cases'},'canvas')
    print(json.dumps({k:report.get(k) for k in ('status','capabilities','error','scope')},ensure_ascii=False,indent=2))
    if report['status']!='pass':raise SystemExit(1)


if __name__=='__main__':main()

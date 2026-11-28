"""Check native WebRTC blocking/masking and no direct STUN in protected modes."""
import argparse
import json
from pathlib import Path
import sys
import threading
import time
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.native_probe import evaluate
from tools.verify_native_core import Handler
from exradrect.native_persona import hashes,register_verified
from tests.udp_fixture import UdpFixture

DISABLED=r'''(async()=>{
const check=w=>{try{const pc=new w.RTCPeerConnection();pc.close();return false}catch(e){return e.name==='NotSupportedError'}};
const main=check(window),frame=document.createElement('iframe');document.body.append(frame);
const child=check(frame.contentWindow);frame.remove();return JSON.stringify({main,child});})()'''
NORMAL=r'''(async()=>{
const candidate=new RTCIceCandidate({candidate:'candidate:1 1 udp 2122260223 192.168.7.8 5000 typ host raddr 192.168.7.9 rport 5001',sdpMid:'0'});
const pc=new RTCPeerConnection({iceServers:[{urls:'stun:127.0.0.1:STUN_PORT'}]});
const observed=[];pc.onicecandidate=e=>{if(e.candidate)observed.push(e.candidate.toJSON())};
try {pc.createDataChannel('probe');const offer=await pc.createOffer();await pc.setLocalDescription(offer);
await new Promise(r=>setTimeout(r,2500));const stats=await pc.getStats();
return JSON.stringify({candidate:candidate.candidate,address:candidate.address,related:candidate.relatedAddress,json:candidate.toJSON(),offer:offer.sdp,local:pc.localDescription.sdp,stats:[...stats.values()].filter(x=>x.type.includes('candidate')),observed});
}finally{pc.close()}})()'''

def verify(core):
    before=hashes(core);server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start();cases=[]
    try:
        url='http://127.0.0.1:'+str(server.server_port)+'/'
        blocked=evaluate(core,{'webrtc':'disabled'},url,DISABLED)
        if not blocked.get('main') or not blocked.get('child'):raise ValueError('WebRTC constructors were not blocked in both realms')
        cases.append({'mode':'disabled','pass':True})
        for mode in ('protected','spoof','real'):
            fixture=UdpFixture(stun=True)
            try:
                env={} if mode=='protected' else {'webrtc':mode}
                if mode=='spoof':env['webrtc_mask_ip']='8.8.4.4'
                actual=evaluate(core,env,url,NORMAL.replace('STUN_PORT',str(fixture.origin.getsockname()[1])))
                if mode in ('protected','spoof') and fixture.origin_sources:raise ValueError(mode+': direct STUN observed')
                if mode=='real' and not fixture.origin_sources:raise ValueError('Real mode did not send STUN to local fixture')
                if mode=='spoof':
                    if actual.get('address')!='8.8.4.4' or actual.get('related')!='8.8.4.4':raise ValueError('Candidate fields not masked')
                    if '192.168.7.' in json.dumps(actual):raise ValueError('Original candidate address exposed')
                    for row in actual.get('stats',[]):
                        for key in ('address','ip','relatedAddress'):
                            if key in row and row[key]!='8.8.4.4':raise ValueError('Candidate stats not masked')
                elif actual.get('address')!='192.168.7.8':raise ValueError('Normal candidate constructor changed')
                cases.append({'mode':mode,'pass':True,'direct_stun_packets':len(fixture.origin_sources)})
            finally:fixture.close()
        if hashes(core)!=before:raise ValueError('Core changed during verification')
        return {'format':1,'status':'pass','core':str(core.resolve()),'time':time.time(),'files':before,
                'capabilities':['webrtc_modes'],'cases':cases,'scope':'native constructor blocking, candidate/SDP/stats presentation masking and local STUN route isolation; no external checker acceptance'}
    finally:server.shutdown();server.server_close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--browser',type=Path,default=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src/out/Exradrect/chrome.exe');p.add_argument('--register',action='store_true');args=p.parse_args()
    try:report=verify(args.browser)
    except Exception as error:report={'status':'blocked','capabilities':[],'error':str(error)}
    Path('outputs/webrtc-modes-acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    if args.register and report['status']=='pass':register_verified(report,'webrtc_modes')
    print(json.dumps({k:v for k,v in report.items() if k not in ('files','cases')},ensure_ascii=False),flush=True)
    raise SystemExit(report['status']!='pass')

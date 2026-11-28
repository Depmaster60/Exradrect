"""Real ICE/STUN and DataChannel through an instrumented SOCKS5 UDP upstream."""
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
from exradrect.socks_udp import WebRtcUdpGateway
from tests.udp_fixture import UdpFixture
from tools.native_probe import evaluate,AcceptanceFailure
from tools.verify_native_core import Handler

EXPRESSION=r'''(async()=>{
const candidates=[],errors=[];const config={iceServers:[{urls:'stun:127.0.0.1:STUN_PORT'}]};
const a=new RTCPeerConnection(config),b=new RTCPeerConnection(config);
for(const pc of [a,b]){pc.onicecandidate=e=>{if(e.candidate){const c=e.candidate;candidates.push({type:c.type,address:c.address,port:c.port,protocol:c.protocol,relatedAddress:c.relatedAddress})}};pc.onicecandidateerror=e=>errors.push(e.errorCode)}
const gather=pc=>pc.iceGatheringState==='complete'?Promise.resolve():new Promise(r=>{const t=setTimeout(()=>{pc.removeEventListener('icegatheringstatechange',f);r()},12000);const f=()=>{if(pc.iceGatheringState==='complete'){clearTimeout(t);pc.removeEventListener('icegatheringstatechange',f);r()}};pc.addEventListener('icegatheringstatechange',f)});
let echo=false,timer;
try{
 const channel=a.createDataChannel('native-udp-acceptance');
 const received=new Promise(r=>{channel.onmessage=e=>{if(e.data==='native-udp-ok')r(true)};channel.onopen=()=>channel.send('native-udp-ok')});
 b.ondatachannel=e=>e.channel.onmessage=m=>e.channel.send(m.data);
 await a.setLocalDescription(await a.createOffer());await gather(a);
 if(!DENIED){await b.setRemoteDescription(a.localDescription);await b.setLocalDescription(await b.createAnswer());await gather(b);await a.setRemoteDescription(b.localDescription);echo=await Promise.race([received,new Promise(r=>{timer=setTimeout(()=>r(false),15000)})])}
 return JSON.stringify({candidates,errors,echo});
}finally{clearTimeout(timer);a.close();b.close()}
})()'''


def validate_case(case,denied=False):
    observed=case['actual'];candidates=observed.get('candidates',[])
    if denied:
        if candidates or case['origin_sources'] or case['targets']:raise ValueError('UDP denied but candidates or direct STUN traffic observed')
        return
    if observed.get('echo') is not True:raise ValueError('WebRTC DataChannel did not exchange data through UDP proxy')
    ports=case['associate_ports']
    if not case['origin_sources'] or not case['targets'] or len(set(ports))<2:raise ValueError('Proxy route not instrumented for both peers')
    if any(source[1] not in ports for source in case['origin_sources']):raise ValueError('STUN bypassed SOCKS5 UDP upstream')
    if not candidates or not any(c.get('type')=='srflx' for c in candidates):raise ValueError('No real server-reflexive candidates')
    for candidate in candidates:
        if candidate.get('type')!='srflx' or candidate.get('address')!='127.0.0.1' or candidate.get('port') not in ports or candidate.get('protocol')!='udp':
            raise ValueError('ICE candidate differs from actual SOCKS5 UDP egress')
        if candidate.get('relatedAddress') not in (None,'','127.0.0.1','0.0.0.0','::'):raise ValueError('ICE leaked an unrelated interface address')


def verify(core,headed=False):
    before=hashes(core);server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start();cases=[]
    try:
        for denied in (False,True):
            print('[webrtc] '+('UDP denied: no direct fallback' if denied else 'STUN and DataChannel via authenticated UDP'),flush=True)
            fixture=UdpFixture(stun=True,deny=denied);gateway=WebRtcUdpGateway(fixture.proxy())
            try:
                expression=EXPRESSION.replace('STUN_PORT',str(fixture.origin.getsockname()[1])).replace('DENIED','true' if denied else 'false')
                actual=evaluate(core,{'webrtc':'socks5_udp'},'http://127.0.0.1:'+str(server.server_port)+'/',expression,headed,udp_port=gateway.port)
                case={'denied':denied,'actual':actual,'associate_ports':list(fixture.associate_ports),
                      'origin_sources':list(fixture.origin_sources),'targets':list(fixture.targets)}
                cases.append(case);validate_case(case,denied)
            finally:gateway.close();fixture.close()
        after=hashes(core)
        if before!=after:raise ValueError('Core changed during UDP acceptance')
        return {'format':1,'status':'pass','core':str(core.resolve()),'time':time.time(),'files':after,'capabilities':['webrtc_socks5_udp'],'cases':cases,
                'scope':'native IPv4 WebRTC P2P UDP, real srflx ICE, DataChannel and denied-upstream no-direct-fallback; local fixture only; no QUIC/HTTP3 or external proxy acceptance'}
    except (OSError,RuntimeError,ValueError,KeyError) as error:raise AcceptanceFailure(str(error),cases) from None
    finally:server.shutdown();server.server_close()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',type=Path,default=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src/out/Exradrect/chrome.exe')
    p.add_argument('--headed',action='store_true');p.add_argument('--register',action='store_true');p.add_argument('--report',type=Path,default=REGISTRATION.parent/'outputs/webrtc-acceptance-latest.json');args=p.parse_args()
    try:report=verify(args.browser,args.headed)
    except (OSError,RuntimeError,ValueError,KeyError) as error:report={'status':'blocked','capabilities':[],'error':str(error),'cases':getattr(error,'cases',[])}
    args.report.parent.mkdir(parents=True,exist_ok=True);atomic_write(args.report,json.dumps(report,ensure_ascii=False,indent=2).encode())
    if args.register and report['status']=='pass':register_verified({k:v for k,v in report.items() if k!='cases'},'webrtc_udp')
    print(json.dumps({k:report.get(k) for k in ('status','capabilities','error','scope')},ensure_ascii=False,indent=2))
    if report['status']!='pass':raise SystemExit(1)


if __name__=='__main__':main()

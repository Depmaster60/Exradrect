"""Real native privacy probes, including negative controls, on temporary profiles."""
import argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import hashlib
import sys
import tempfile
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from exradrect.environment_runtime import launch_environment
from exradrect.model import browser_arguments
from exradrect.native_persona import REGISTRATION,hashes,register_verified
from exradrect.archives import atomic_write

PROBE=Path(__file__).resolve().parents[1]/'exradrect'/'web'/'privacy-probe.js'


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_GET(self):
        script=self.path=='/privacy-probe.js'
        data=PROBE.read_bytes() if script else b'<!doctype html><title>Exradrect privacy verification</title><body><script src="/privacy-probe.js"></script></body>'
        self.send_response(200);self.send_header('Content-Type','text/javascript' if script else 'text/html');self.send_header('Content-Length',str(len(data)))
        self.end_headers();self.wfile.write(data)


def read_case(core,origin,environment,headed=False):
    with tempfile.TemporaryDirectory(prefix='privacy-api-',dir=REGISTRATION.parent) as temp:
        log=Path(temp)/'launch.log'
        with log.open('wb') as diagnostics:
            try:controller=launch_environment(str(core),browser_arguments(temp,{'environment':environment})[:-1],[],{},extra_args=[] if headed else ['--headless=new'],stderr=diagnostics)
            except RuntimeError as error:
                diagnostics.flush();tail=log.read_bytes()[-4096:].decode('utf-8',errors='replace')
                raise RuntimeError(str(error)+'\nChromium stderr: '+tail) from None
        try:
            # These permissions are granted only for known synthetic capture devices
            # on this throwaway local origin. Physical-device cases never request them.
            if environment.get('media')=='synthetic':
                controller.protocol.call('Browser.grantPermissions',{'origin':origin,'permissions':['audioCapture','videoCapture']})
            session=controller.open_page(origin+'/')['sessionId']
            deadline=time.monotonic()+15
            while True:
                value=controller.protocol.call('Runtime.evaluate',{'expression':"typeof exradrectPrivacyProbe==='function'",'returnByValue':True},session)
                if value.get('result',{}).get('value') is True:break
                if time.monotonic()>deadline:raise ValueError('Privacy probe did not load')
                time.sleep(.1)
            expression='exradrectPrivacyProbe('+json.dumps({'captureSynthetic':environment.get('media')=='synthetic'})+').then(async page=>{const f=document.createElement("iframe");f.src="/frame";document.body.append(f);await new Promise(r=>f.onload=r);return JSON.stringify({page,frame:await f.contentWindow.exradrectPrivacyProbe()})})'
            reply=controller.protocol.call('Runtime.evaluate',{'expression':expression,'returnByValue':True,'awaitPromise':True},session,timeout=30)
            if reply.get('exceptionDetails'):raise ValueError('Privacy API probe exception: '+str(reply['exceptionDetails']))
            return json.loads(reply['result']['value'])
        finally:
            try:controller.protocol.call('Browser.close',timeout=3);controller.process.wait(timeout=8)
            except Exception:
                if controller.process.poll() is None:controller.process.terminate();controller.process.wait(timeout=5)
            finally:controller.close()


def check_audio(surface):
    value=surface['audio'];a=value['first'];b=value['second'];silent=value['silence']
    if not a['finite'] or not a['eventSameBuffer'] or not a['userBufferUnchanged']:raise ValueError('Audio compatibility failed')
    if not a['hash']==a['copyHash']==a['repeatHash']==b['hash']:raise ValueError('Audio reads are inconsistent')
    if silent['nonzero']!=0:raise ValueError('Silent audio was modified')
    if a['nonzero']==0 or a['length']!=8192 or a['sampleRate']!=44100:raise ValueError('Audio probe shape differs')
    return a['hash']


def validate(cases,language):
    failures={};passed=[]
    def check(capability,callback):
        try:callback();passed.append(capability)
        except (ValueError,KeyError,TypeError,AssertionError) as error:failures[capability]=str(error) or type(error).__name__
    def audio():
        for scope in ('page','frame'):
            baseline=check_audio(cases['baseline'][scope]);first=check_audio(cases['seed_a'][scope]);second=check_audio(cases['seed_b'][scope])
            if len({baseline,first,second})!=3:raise ValueError('Audio did not change across independent seeds and baseline')
            if first!=check_audio(cases['seed_a_restart'][scope]):raise ValueError('Audio seed changed on restart')
        if check_audio(cases['seed_a']['page'])!=check_audio(cases['seed_a']['frame']):raise ValueError('Audio differs between page and iframe')
    def fonts():
        for scope in ('page','frame'):
            base=cases['baseline'][scope]['fonts'];restricted=cases['seed_a'][scope]['fonts']
            if not base.get('Arial') or not restricted.get('Arial'):raise ValueError('Windows core Arial missing or broken')
            if not any(base.get(name) for name in ('Wingdings','Ink Free')):raise ValueError('No installed excluded font: missing negative control')
            if any(restricted.get(name) for name in ('Wingdings','Ink Free','Exradrect nonexistent font')):raise ValueError('Excluded local font is still accessible')
    def voices():
        baseline=cases['baseline']['page']['voices']
        if not any(v['lang'][:2].lower()==language for v in baseline):raise ValueError('No installed voice of tested language')
        for scope in ('page','frame'):
            chosen=cases['seed_a'][scope]['voices']
            if len(chosen)!=1 or chosen[0]['lang'][:2].lower()!=language:raise ValueError('Voice list not filtered')
            if chosen[0]['name'] not in [v['name'] for v in baseline]:raise ValueError('Voice is fabricated')
            if chosen!=cases['seed_a_restart'][scope]['voices']:raise ValueError('Voice changed with same seed')
            if cases['empty_voice'][scope]['voices']:raise ValueError('Uninstalled language did not produce empty list')
    def media():
        page=cases['synthetic']['page'];tracks=page['capture']
        if {t['kind'] for t in tracks}!={'audio','video'}:raise ValueError('Synthetic capture failed')
        if not all('fake' in t['label'].lower() for t in tracks):raise ValueError('Capture was not identified as synthetic')
        devices=page['devices']
        for track in tracks:
            kind='videoinput' if track['kind']=='video' else 'audioinput'
            if not any(d['kind']==kind and d['deviceId']==track['settings'].get('deviceId') for d in devices):raise ValueError('Track deviceId and enumerateDevices disagree')
    check('audio_offline_noise',audio);check('fonts_allowlist',fonts);check('voices_filtered',voices);check('media_synthetic',media)
    return passed,failures


def verify(core,headed=False):
    before=hashes(core);server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    origin='http://127.0.0.1:'+str(server.server_port);cases={}
    try:
        cases['baseline']=read_case(core,origin,{},headed)
        voices=cases['baseline']['page'].get('voices',[])
        language=next((v['lang'][:2].lower() for v in voices if len(v['lang'])>=2 and v['lang'][:2].isascii() and v['lang'][:2].isalpha()),'en')
        common={'audio_noise':True,'font_policy':'windows-core','voice_language':language,'privacy_seed':'a'*32}
        for name,env in [('seed_a',common),('seed_a_restart',common),('seed_b',{**common,'privacy_seed':'b'*32}),('empty_voice',{'voice_language':'zz','privacy_seed':'a'*32}),('synthetic',{'media':'synthetic'})]:
            cases[name]=read_case(core,origin,env,headed)
        passed,failures=validate(cases,language)
        after=hashes(core)
        if before!=after:raise ValueError('Core changed during privacy verification')
        return {'format':1,'core':str(core.resolve()),'files':after,'time':time.time(),'capabilities':passed,'failures':failures,
                'scope':'page and same-origin iframe; offline audio only; CSS local fonts only; voices list only; synthetic capture only',
                'cases':cases}
    finally:server.shutdown();server.server_close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',type=Path,default=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src/out/Exradrect/chrome.exe')
    parser.add_argument('--headed',action='store_true');parser.add_argument('--register',action='store_true')
    parser.add_argument('--report',type=Path,default=REGISTRATION.parent/'outputs'/'privacy-acceptance-latest.json')
    args=parser.parse_args()
    try:report=verify(args.browser,args.headed);report['status']='pass' if not report['failures'] else 'partial'
    except (OSError,RuntimeError,ValueError,KeyError) as error:
        report={'format':1,'status':'blocked','time':time.time(),'capabilities':[],
                'failures':{'browser_launch':str(error)},'scope':'No native API or external checker result obtained'}
    args.report.parent.mkdir(parents=True,exist_ok=True);atomic_write(args.report,json.dumps(report,ensure_ascii=False,indent=2).encode())
    if args.register and report['capabilities']:
        compact={key:value for key,value in report.items() if key!='cases'}
        compact['evidence_sha256']=hashlib.sha256(args.report.read_bytes()).hexdigest()
        register_verified(compact,'privacy')
    print(json.dumps({'capabilities':report['capabilities'],'failures':report['failures'],'scope':report['scope']},indent=2))
    if report['failures']:raise SystemExit(1)


if __name__=='__main__':main()

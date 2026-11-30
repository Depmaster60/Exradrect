"""Read-only browser observations, bound to the exact saved configuration."""
import hashlib
import json
import time
from .archives import atomic_write
from .model import valid_id

EXPRESSION=r'''(async()=>{
const r={ua:navigator.userAgent,languages:[...navigator.languages],timezone:Intl.DateTimeFormat().resolvedOptions().timeZone,cpu:navigator.hardwareConcurrency,memory:navigator.deviceMemory??null,dnt:navigator.doNotTrack,platform:navigator.platform,screen:{width:screen.width,height:screen.height,scale:devicePixelRatio}};
r.locale=Intl.DateTimeFormat().resolvedOptions().locale;r.webdriver=navigator.webdriver;r.secureContext=isSecureContext;
const clockNow=new Date();r.clock={epoch_ms:clockNow.getTime(),utc:clockNow.toISOString(),local:clockNow.toString(),offset_minutes:clockNow.getTimezoneOffset(),date_local:clockNow.getFullYear()+'-'+String(clockNow.getMonth()+1).padStart(2,'0')+'-'+String(clockNow.getDate()).padStart(2,'0')+' '+[clockNow.getHours(),clockNow.getMinutes(),clockNow.getSeconds()].map(value=>String(value).padStart(2,'0')).join(':'),intl_local:new Intl.DateTimeFormat('en-GB',{dateStyle:'short',timeStyle:'medium'}).format(clockNow)};
try{r.clientHints=navigator.userAgentData?await navigator.userAgentData.getHighEntropyValues(['architecture','bitness','platformVersion','fullVersionList']):null}catch{r.clientHints=null}
let infoGl;try{infoGl=document.createElement('canvas').getContext('webgl');const e=infoGl?.getExtension('WEBGL_debug_renderer_info');r.webgl=infoGl?{vendor:infoGl.getParameter(e?e.UNMASKED_VENDOR_WEBGL:infoGl.VENDOR),renderer:infoGl.getParameter(e?e.UNMASKED_RENDERER_WEBGL:infoGl.RENDERER)}:null}catch{r.webgl=null}finally{try{infoGl?.getExtension('WEBGL_lose_context')?.loseContext()}catch{}}
let gpuTimer;try{const a=await Promise.race([navigator.gpu?.requestAdapter(),new Promise((_,reject)=>{gpuTimer=setTimeout(()=>reject(Error('WebGPU timeout')),8000)})]);r.webgpu=a?{vendor:a.info?.vendor,architecture:a.info?.architecture,device:a.info?.device,description:a.info?.description}:null}catch{r.webgpu=null}finally{clearTimeout(gpuTimer)}
r.voices=typeof speechSynthesis==='undefined'?[]:speechSynthesis.getVoices().map(v=>({name:v.name,lang:v.lang}));return JSON.stringify(r)})()'''
EXPRESSION=EXPRESSION.replace("r.voices=",r'''r.webglHealth={};
for(const type of ['webgl','webgl2']){let gl;try{const c=document.createElement('canvas');c.width=c.height=1;gl=c.getContext(type,{preserveDrawingBuffer:true});
if(!gl){r.webglHealth[type]={available:false};continue}
gl.clearColor(67/255,101/255,149/255,1);gl.clear(gl.COLOR_BUFFER_BIT);const bytes=new Uint8Array(4);gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,bytes);
r.webglHealth[type]={available:true,error:gl.getError(),context_lost:gl.isContextLost(),clear_read_ok:[67,101,149,255].every((v,i)=>Math.abs(v-bytes[i])<=1)};
}catch(error){r.webglHealth[type]={available:!!gl,error:String(error)}}finally{try{gl?.getExtension('WEBGL_lose_context')?.loseContext()}catch{}}}
r.voices=''')



def digest(cfg):return hashlib.sha256(json.dumps(cfg,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def compare(environment,observed):
    expected={key:environment[key] for key in ('languages','timezone','cpu','screen') if key in environment}
    if 'device_memory' in environment:expected['memory']=environment['device_memory']
    if 'dnt' in environment:expected['dnt']='1' if environment['dnt'] else None
    if 'identity' in environment:
        from .fingerprint_model import user_agent
        expected['ua']=user_agent(environment['identity'])
    if 'gpu' in environment:
        from .native_persona import GPU_PRESETS
        gpu=GPU_PRESETS[environment['gpu']]
        expected['webgl']={key:gpu[key] for key in ('vendor','renderer')}
        if environment.get('webgpu_mode','webgl')=='webgl':
            expected['webgpu.vendor']=gpu['webgpu_vendor'];expected['webgpu.description']=gpu['description']
    if environment.get('webgpu_mode')=='disabled':expected['webgpu']=None
    checks=[]
    for key,value in expected.items():
        actual=observed
        for part in key.split('.'):actual=actual.get(part) if isinstance(actual,dict) else None
        checks.append({'field':key,'expected':value,'actual':actual,'matches':value==actual})
    for api,health in observed.get('webglHealth',{}).items():
        for key,want in [('available',True),('error',0),('context_lost',False),('clear_read_ok',True),('shader_compile_ok',True),('program_link_ok',True),('draw_read_ok',True)]:
            if key in ('shader_compile_ok','program_link_ok','draw_read_ok') and key not in health:continue
            actual=health.get(key)
            checks.append({'field':api+'.'+key,'expected':want,'actual':actual,'matches':type(actual) is type(want) and actual==want})
    return checks


def path_for(store,pid):
    from .store import private_file
    valid_id(pid);folder=store.root/'observations';path=folder/(pid+'.json')
    if folder.resolve() != folder:raise ValueError('Небезопасный файл проверки.')
    private_file(path)
    return path


def collect_observation(controller):
    """Browser-only work; may run off the Tk/SQLite owner thread."""
    if controller.error:raise RuntimeError(controller.error)
    page=controller.open_page(controller.check_url());session=page['sessionId']
    deadline=time.monotonic()+12
    while True:
        state=controller.protocol.call('Runtime.evaluate',{'expression':"JSON.stringify({ready:document.readyState==='complete',url:location.href})",'returnByValue':True},session)
        value=state.get('result',{}).get('value')
        try:ready=json.loads(value) if isinstance(value,str) else {}
        except ValueError:ready={}
        # Check the exact resource and fragment, not a stale about:blank context.
        if ready.get('ready') and ready.get('url')==controller.check_url():break
        if time.monotonic()>=deadline:raise ValueError('Диагностическая страница не завершила загрузку.')
        time.sleep(.05)
    result=controller.protocol.call('Runtime.evaluate',{'expression':EXPRESSION,'returnByValue':True,'awaitPromise':True},session,timeout=25)
    if result.get('exceptionDetails'):raise ValueError('Не удалось прочитать отпечаток из вкладки.')
    raw=result.get('result',{}).get('value','')
    if not isinstance(raw,str) or len(raw)>128*1024:raise ValueError('Некорректный ответ проверки.')
    observed=json.loads(raw)
    if not isinstance(observed,dict):raise ValueError('Некорректный ответ проверки.')
    observed['measured_at']=time.time()
    try:
        info=controller.protocol.call('SystemInfo.getInfo',{},timeout=8).get('gpu',{})
        if not isinstance(info,dict):raise ValueError()
        attributes=info.get('auxAttributes',{})
        observed['gpuSystem']={'devices':[{key:device.get(key) for key in ('vendorId','deviceId','vendorString','deviceString','driverVendor','driverVersion')} for device in info.get('devices',[])[:8]],
                              'featureStatus':info.get('featureStatus',{}),
                              'renderer':attributes.get('gl_renderer'),'vendor':attributes.get('gl_vendor')}
    except Exception:observed['gpuSystem']={'status':'not_available'}
    return observed


def save_observation(store,pid,cfg,observed,effective_environment=None):
    """Persist on the store owner thread after checking the original config."""
    if digest(cfg)!=digest(json.loads(store.get(pid)['config'])):raise ValueError('Настройки изменились во время проверки. Повторите измерение.')
    expected=effective_environment if isinstance(effective_environment,dict) else cfg['environment']
    report={'format':1,'profile_id':pid,'config_digest':digest(cfg),'time':time.time(),'observed':observed,'checks':compare(expected,observed),
            'effective_environment':expected,
            'source':'fresh local diagnostic page',
            'scope':'single page; worker, network headers and leak protection not verified'}
    path=path_for(store,pid);path.parent.mkdir(exist_ok=True);atomic_write(path,json.dumps(report,ensure_ascii=False).encode())
    return report


def measure(store,pid,controller):
    cfg=json.loads(store.get(pid)['config'])
    effective=getattr(controller,'environment',None)
    return save_observation(store,pid,cfg,collect_observation(controller),effective if isinstance(effective,dict) else None)


def latest(store,pid,cfg):
    path=path_for(store,pid)
    if not path.exists():return None
    try:
        if path.stat().st_size>256*1024:return None
        report=json.loads(path.read_text(encoding='utf-8'))
        if report.get('format')!=1 or report.get('profile_id',pid)!=pid or report.get('config_digest')!=digest(cfg):return None
        return report
    except (ValueError,OSError):return None

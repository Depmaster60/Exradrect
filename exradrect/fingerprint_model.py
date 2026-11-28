"""Synthetic constrained presets, not a database of captured real devices."""
import re
import secrets


from .native_persona import GPU_PRESETS, REFERENCE_GPUS

# Templates for synthetic profiles. Each tuple is (logical processors, deviceMemory).
# Match the complete adapter description so an integrated or laptop variant
# does not inherit a similarly named desktop card's template.
MODEL_CONFIGS = {
    'Intel(R) HD Graphics 500': ((4, 4),),
    'Intel(R) HD Graphics 620': ((4, 8),),
    'Intel(R) UHD Graphics 620': ((4, 8), (8, 8)),
    'Intel(R) UHD Graphics 630': ((6, 8), (12, 8)),
    'Intel(R) Iris(R) Xe Graphics': ((8, 8), (12, 8)),
    'Intel(R) Arc(TM) A750 Graphics': ((12, 8), (16, 8)),
    'Intel(R) Arc(TM) A770 Graphics': ((12, 8), (16, 8)),
    'AMD Radeon RX 580': ((8, 8), (12, 8)),
    'AMD Radeon RX 5600 XT': ((12, 8),),
    'AMD Radeon RX 5700 XT': ((12, 8), (16, 8)),
    'AMD Radeon RX 6600': ((12, 8), (16, 8)),
    'AMD Radeon RX 6700 XT': ((12, 8), (16, 8)),
    'AMD Radeon RX 7800 XT': ((12, 8), (16, 8)),
    'NVIDIA GeForce GT 1030': ((4, 4), (8, 8)),
    'NVIDIA GeForce GTX 1050 Ti': ((4, 8), (8, 8)),
    'NVIDIA GeForce GTX 1060 6GB': ((8, 8), (12, 8)),
    'NVIDIA GeForce GTX 1650': ((8, 8), (12, 8)),
    'NVIDIA GeForce RTX 2060 SUPER': ((12, 8), (16, 8)),
    'NVIDIA GeForce RTX 3060': ((12, 8), (16, 8)),
    'NVIDIA GeForce RTX 3070': ((12, 8), (16, 8)),
    'NVIDIA GeForce RTX 4070': ((12, 8), (16, 8)),
    'NVIDIA GeForce RTX 4080': ((16, 8), (24, 8)),
}

PROFILE_HARDWARE = (
    ('amd_radeon_610m', 8, 8),
    ('amd_radeon_680m', 20, 8),
    ('amd_radeon_890m', 20, 4),
    ('amd_rx6400', 12, 8),
    *((key, threads, memory) for key in REFERENCE_GPUS
      for threads, memory in MODEL_CONFIGS.get(GPU_PRESETS[key]['description'], ())),
)


def random_hardware():
    gpu, cpu, memory = secrets.choice(PROFILE_HARDWARE)
    return {'gpu': gpu, 'cpu': cpu, 'device_memory': memory}


def random_environment(version,native=False,*,emulate_screen=False,emulate_gpu=False):
    match=re.fullmatch(r'(\d+)\.\d+\.\d+\.\d+',version or '')
    if not match: raise ValueError('Сначала выберите ядро Chromium с определяемой версией.')
    environment={'identity':{'platform':secrets.choice(['Windows 10','Windows 11']),
        'browser_major':int(match[1]),'seed':secrets.token_hex(16)},
        'cpu':secrets.choice([4,8,12,16]),'timezone_mode':'proxy','geolocation_mode':'proxy','languages_mode':'proxy',
        'dnt':secrets.choice([True,False])}
    # Normal window/display metrics are the default. Explicit QA emulation
    # remains available; choosing an arbitrary DPR is not device emulation.
    if emulate_screen:
        width,height,scale=secrets.choice([(1366,768,1),(1920,1080,1),(1920,1080,1.25),(2560,1440,1)])
        environment['screen']={'width':width,'height':height,'scale':scale}
    if native:
        environment['device_memory']=secrets.choice([4,8])
    if native and emulate_gpu:
        environment.update(random_hardware())
        environment.pop('dnt')
    return environment


def user_agent(identity):
    return ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
            f'(KHTML, like Gecko) Chrome/{identity["browser_major"]}.0.0.0 Safari/537.36')


def ua_override(environment,browser_info):
    identity=environment.get('identity')
    if not identity: return None
    match=re.search(r'/(\d+\.\d+\.\d+\.\d+)',browser_info.get('product',''))
    if not match or int(match[1].split('.')[0])!=identity['browser_major']:
        raise ValueError('Версия ядра изменилась. Создайте новый отпечаток для текущего Chromium.')
    full=match[1]; major=full.split('.')[0]
    params={'userAgent':user_agent(identity),'platform':'Win32','userAgentMetadata':{
        'brands':[{'brand':'Chromium','version':major},{'brand':'Not_A Brand','version':'99'}],
        'fullVersionList':[{'brand':'Chromium','version':full},{'brand':'Not_A Brand','version':'99.0.0.0'}],
        'platform':'Windows','platformVersion':'10.0.0' if identity['platform']=='Windows 10' else '15.0.0',
        'architecture':'x86','bitness':'64','model':'','mobile':False,'wow64':False,'formFactors':['Desktop']}}
    if environment.get('languages'):params['acceptLanguage']=','.join(environment['languages'])
    return params

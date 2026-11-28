"""Native surface settings; activation requires a tested, hash-bound engine."""
import hashlib
import json
from pathlib import Path

PROJECT=Path(__file__).resolve().parents[1]
REGISTRATION=PROJECT/'native-core.json'
CORE_FILES=('chrome.exe','chrome.dll','blink_common.dll','blink_modules.dll','blink_platform.dll','content.dll','blink_core.dll','services_network_network_service.dll')
CAPABILITIES={'webrtc_modes','device_memory','webgl_info','webgpu_info','audio_offline_noise','voices_filtered','fonts_allowlist','media_synthetic','cpu_native','identity_native','canvas_rgba8','webrtc_socks5_udp'}
GPU_PRESETS={
    'microsoft_basic':{'name':'Microsoft Basic Render Driver','vendor':'Google Inc. (Microsoft)',
        'renderer':'ANGLE (Microsoft, Microsoft Basic Render Driver Direct3D11 vs_5_0 ps_5_0, D3D11)',
        'webgpu_vendor':'microsoft','webgpu_architecture':'','description':'Microsoft Basic Render Driver',
        'cpu':[2,4,8],'memory':[4,8,16,32]},
    'intel_iris_xe':{'name':'Intel Iris Xe Graphics','vendor':'Google Inc. (Intel)',
        'renderer':'ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)',
        'webgpu_vendor':'intel','webgpu_architecture':'','description':'Intel(R) Iris(R) Xe Graphics',
        'cpu':[4,8,12,16],'memory':[8,16,32]},
    'nvidia_rtx_a1000':{'name':'NVIDIA RTX A1000 Laptop GPU','vendor':'Google Inc. (NVIDIA)',
        'renderer':'ANGLE (NVIDIA, NVIDIA RTX A1000 Laptop GPU Direct3D11 vs_5_0 ps_5_0, D3D11)',
        'webgpu_vendor':'nvidia','webgpu_architecture':'','description':'NVIDIA RTX A1000 Laptop GPU',
        'cpu':[4,8,12,16,24],'memory':[8,16,32]},
    # Normalized Windows/D3D11 metadata templates for existing GPU models.
    # These are not captured full fingerprints or GPU capability emulation.
    'amd_vega8':{'name':'AMD Radeon Vega 8 Graphics','vendor':'Google Inc. (AMD)',
        'renderer':'ANGLE (AMD, AMD Radeon(TM) Vega 8 Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)',
        'webgpu_vendor':'amd','webgpu_architecture':'','description':'AMD Radeon(TM) Vega 8 Graphics',
        'cpu':[4,8],'memory':[4,8,16,32]},
    'intel_uhd620':{'name':'Intel UHD Graphics 620','vendor':'Google Inc. (Intel)',
        'renderer':'ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0, D3D11)',
        'webgpu_vendor':'intel','webgpu_architecture':'','description':'Intel(R) UHD Graphics 620',
        'cpu':[4,8],'memory':[4,8,16,32]},
    'intel_uhd630':{'name':'Intel UHD Graphics 630','vendor':'Google Inc. (Intel)',
        'renderer':'ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0, D3D11)',
        'webgpu_vendor':'intel','webgpu_architecture':'','description':'Intel(R) UHD Graphics 630',
        'cpu':[4,6,8,12,16],'memory':[4,8,16,32]},
    'nvidia_gtx1650':{'name':'NVIDIA GeForce GTX 1650','vendor':'Google Inc. (NVIDIA)',
        'renderer':'ANGLE (NVIDIA, NVIDIA GeForce GTX 1650 Direct3D11 vs_5_0 ps_5_0, D3D11)',
        'webgpu_vendor':'nvidia','webgpu_architecture':'','description':'NVIDIA GeForce GTX 1650',
        'cpu':[4,6,8,12,16],'memory':[4,8,16,32]},
}

_D3D11 = 'Direct3D11 vs_5_0 ps_5_0, D3D11'
_D3D9_GTX_750_TI = 'Direct3D9Ex vs_3_0 ps_3_0, nvd3dumx.dll-10.18.13.5582'
_WINDOWS_GPU_MODELS = {
    'AMD': (
        ('amd_radeon_graphics_1506', 'AMD Radeon(TM) Graphics', '1506'),
        ('amd_rx580_2048sp', 'AMD Radeon RX 580 2048SP', '6FDF'),
        ('amd_radeon_r7', 'AMD Radeon R7 Graphics', '9874'),
        ('amd_rx7800_xt', 'AMD Radeon RX 7800 XT', '747E'),
        ('amd_vega10', 'AMD Radeon(TM) Vega 10 Graphics', '15D8'),
        ('amd_radeon_610m', 'AMD Radeon(TM) 610M', '1506'),
        ('amd_radeon_680m', 'AMD Radeon(TM) 680M', '1681'),
        ('amd_radeon_890m', 'AMD Radeon(TM) 890M Graphics', '150E'),
        ('amd_rx6400', 'AMD Radeon RX 6400', '743F'),
        ('amd_vega3', 'AMD Radeon(TM) Vega 3 Graphics', '15DD'),
    ),
    'Intel': (
        ('intel_hd515', 'Intel(R) HD Graphics 515', '191E'),
        ('intel_hd_22b0', 'Intel(R) HD Graphics', '22B0'),
        ('intel_iris540', 'Intel(R) Iris(R) Graphics 540', '1926'),
        ('intel_uhd_9b21', 'Intel(R) UHD Graphics', '9B21'),
        ('intel_iris_plus650', 'Intel(R) Iris(R) Plus Graphics 650', '5927'),
    ),
    'NVIDIA': (
        ('nvidia_gtx750_ti', 'NVIDIA GeForce GTX 750 Ti', '1380'),
        ('nvidia_quadro_p1000', 'NVIDIA Quadro P1000', '1CBB'),
        ('nvidia_gt730', 'NVIDIA GeForce GT 730', '1287'),
        ('nvidia_gtx1060', 'NVIDIA GeForce GTX 1060', '1C20'),
        ('nvidia_gtx1080_ti', 'NVIDIA GeForce GTX 1080 Ti', '1B06'),
        ('nvidia_quadro_p400', 'NVIDIA Quadro P400', '1CB3'),
        ('nvidia_quadro_p2000', 'NVIDIA Quadro P2000', '1C30'),
        ('nvidia_gtx980', 'NVIDIA GeForce GTX 980', '13C0'),
        ('nvidia_gtx1050_1c91', 'NVIDIA GeForce GTX 1050', '1C91'),
        ('nvidia_940mx', 'NVIDIA GeForce 940MX', '134D'),
        ('nvidia_rtx_a5000', 'NVIDIA RTX A5000', '2231'),
        ('nvidia_rtx_a2000', 'NVIDIA RTX A2000', '2531'),
        ('nvidia_quadro_p600', 'NVIDIA Quadro P600', '1CB2'),
        ('nvidia_gtx1080', 'NVIDIA GeForce GTX 1080', '1B80'),
        ('nvidia_gtx1070', 'NVIDIA GeForce GTX 1070', '1B81'),
        ('nvidia_gtx1060_6gb', 'NVIDIA GeForce GTX 1060 6GB', '1C03'),
        ('nvidia_gtx1050_ti', 'NVIDIA GeForce GTX 1050 Ti', '1C82'),
        ('nvidia_gtx1050_1c81', 'NVIDIA GeForce GTX 1050', '1C81'),
        ('nvidia_gtx950', 'NVIDIA GeForce GTX 950', '1402'),
        ('nvidia_gtx750_ti_d3d9ex', 'NVIDIA GeForce GTX 750 Ti', '1380', _D3D9_GTX_750_TI),
        ('nvidia_gt630', 'NVIDIA GeForce GT 630', '1284'),
        ('nvidia_rtx4090', 'NVIDIA GeForce RTX 4090', '2684'),
        ('nvidia_rtx4080_super', 'NVIDIA GeForce RTX 4080 SUPER', '2702'),
        ('nvidia_rtx4080', 'NVIDIA GeForce RTX 4080', '2704'),
        ('nvidia_rtx4070_ti', 'NVIDIA GeForce RTX 4070 Ti', '2782'),
        ('nvidia_rtx4070', 'NVIDIA GeForce RTX 4070', '2709'),
        ('nvidia_rtx4060', 'NVIDIA GeForce RTX 4060', '2817'),
        ('nvidia_rtx3080', 'NVIDIA GeForce RTX 3080', '2206'),
        ('nvidia_rtx3070_ti_laptop', 'NVIDIA GeForce RTX 3070 Ti Laptop GPU', '24A0'),
        ('nvidia_rtx3060_ti', 'NVIDIA GeForce RTX 3060 Ti', '2486'),
        ('nvidia_rtx3060_2504', 'NVIDIA GeForce RTX 3060', '2504'),
        ('nvidia_rtx3060_2487', 'NVIDIA GeForce RTX 3060', '2487'),
        ('nvidia_rtx3050_ti_laptop', 'NVIDIA GeForce RTX 3050 Ti Laptop GPU', '25A0'),
        ('nvidia_rtx2080', 'NVIDIA GeForce RTX 2080', '1E82'),
        ('nvidia_rtx2070', 'NVIDIA GeForce RTX 2070', '1F50'),
    ),
}


def _windows_gpu_preset(vendor, description, device, backend=_D3D11):
    return {
        'name': description,
        'vendor': f'Google Inc. ({vendor})',
        'renderer': f'ANGLE ({vendor}, {description} (0x{device.zfill(8)}) {backend})',
        'webgpu_vendor': vendor.lower(),
        'webgpu_architecture': '',
        'description': description,
        'cpu': [2, 4, 6, 8, 12, 16, 20, 24, 32],
        'memory': [2, 4, 8, 16, 32],
    }


for _vendor, _models in _WINDOWS_GPU_MODELS.items():
    for _key, *_model in _models:
        GPU_PRESETS[_key] = _windows_gpu_preset(_vendor, *_model)


from .hardware_catalog import extend_presets
REFERENCE_GPUS = extend_presets(GPU_PRESETS)


def gpu_choices(vendor=None,platform=None):
    """Atomic catalog pairs; the current engine only supports Windows metadata."""
    if platform not in (None,'Штатная','Windows 10','Windows 11'):return []
    return [(key,item) for key,item in GPU_PRESETS.items() if vendor is None or item['vendor']==vendor]


def required(environment):
    result=set()
    if 'cpu' in environment:result.add('cpu_native')
    if 'identity' in environment:result.add('identity_native')
    if environment.get('canvas_noise'):result.add('canvas_rgba8')
    if environment.get('webrtc')=='socks5_udp':result.add('webrtc_socks5_udp')
    if environment.get('webrtc') in ('spoof','disabled'):result.add('webrtc_modes')
    if 'device_memory' in environment:result.add('device_memory')
    if 'gpu' in environment:
        result.add('webgl_info')
        if environment.get('webgpu_mode','webgl')=='webgl':result.add('webgpu_info')
    if environment.get('audio_noise'):result.add('audio_offline_noise')
    if 'voice_language' in environment:result.add('voices_filtered')
    if 'font_policy' in environment:result.add('fonts_allowlist')
    if 'media' in environment:result.add('media_synthetic')
    return result


def native_arguments(environment):
    result=[]
    if environment.get('webrtc')=='disabled':result.append('--exradrect-webrtc-disabled')
    if environment.get('webrtc')=='spoof':
        if not environment.get('webrtc_mask_ip'):raise ValueError('IP WebRTC ещё не определён перед запуском.')
        result.append('--exradrect-webrtc-mask-ip='+environment['webrtc_mask_ip'])
    if 'cpu' in environment:result.append('--exradrect-hardware-concurrency='+str(environment['cpu']))
    if 'identity' in environment:
        platform=environment['identity']['platform']
        if platform not in ('Windows 10','Windows 11'):raise ValueError('Native identity supports Windows 10/11 only')
        result.append('--exradrect-platform='+('windows10' if platform=='Windows 10' else 'windows11'))
    if environment.get('privacy_seed'):result.append('--exradrect-privacy-seed='+environment['privacy_seed'])
    if environment.get('canvas_noise'):result.append('--exradrect-canvas-noise')
    if environment.get('audio_noise'):result.append('--exradrect-audio-noise')
    if environment.get('voice_language'):result.append('--exradrect-voice-language='+environment['voice_language'])
    if environment.get('font_policy'):result.append('--exradrect-fonts='+environment['font_policy'])
    if environment.get('media')=='synthetic':result.append('--use-fake-device-for-media-stream')
    if 'device_memory' in environment:result.append('--exradrect-device-memory='+str(environment['device_memory']))
    if 'gpu' in environment:
        item=GPU_PRESETS[environment['gpu']]
        for flag,key in [('webgl-vendor','vendor'),('webgl-renderer','renderer'),('webgpu-vendor','webgpu_vendor'),
                         ('webgpu-architecture','webgpu_architecture'),('webgpu-description','description')]:
            if flag.startswith('webgpu-') and environment.get('webgpu_mode','webgl')!='webgl':continue
            result.append('--exradrect-'+flag+'='+item[key])
    return result


def hashes(core,names=None):
    folder=Path(core).resolve().parent;result={}
    for name in (CORE_FILES if names is None else names):
        path=folder/name
        with path.open('rb') as stream:sha=hashlib.file_digest(stream,'sha256').hexdigest()
        stat=path.stat();result[name]={'size':stat.st_size,'mtime_ns':stat.st_mtime_ns,'sha256':sha}
    return result


def capabilities(core,verify=False):
    try:
        if REGISTRATION.stat().st_size>65536:return set()
        data=json.loads(REGISTRATION.read_text(encoding='utf-8'))
        path=Path(core).resolve()
        if data.get('format')!=1 or data.get('core')!=str(path):return set()
        names=set(data['files']);legacy=set(CORE_FILES[:-1])
        if names not in (set(CORE_FILES),legacy):return set()
        for name in names:
            file=path.parent/name;stat=file.stat();entry=data['files'][name]
            if stat.st_size!=entry['size'] or stat.st_mtime_ns!=entry['mtime_ns']:return set()
        if verify and hashes(path,names)!=data['files']:return set()
        available=set(data.get('capabilities',[]))&CAPABILITIES
        if names==legacy:available-={'canvas_rgba8','webrtc_socks5_udp'}
        return available
    except (OSError,ValueError,KeyError,TypeError):return set()


def require_native(core,environment):
    needed=required(environment)
    available=capabilities(core,verify=True) if needed else set()
    if needed-available:
        raise ValueError('Ядро ещё не прошло проверку выбранных функций: '+', '.join(sorted(needed-available))+'. Выполните apply-native-core.cmd или отключите эти параметры.')


def register_verified(report,group):
    """Retain other measured capabilities only for exactly the same core files."""
    from .archives import atomic_write
    if report.get('format')!=1 or not set(report['capabilities'])<=CAPABILITIES:raise ValueError('Invalid capability report')
    previous={}
    try:
        candidate=json.loads(REGISTRATION.read_text(encoding='utf-8'))
        if candidate.get('files')==report['files'] and candidate.get('core')==report['core']:previous=candidate
    except (OSError,ValueError):pass
    reports=previous.get('reports',{});reports[group]={key:value for key,value in report.items() if key not in ('files','core','format','reports')}
    all_caps=set()
    for item in reports.values():all_caps.update(item['capabilities'])
    output={**report,'capabilities':sorted(all_caps),'reports':reports}
    data=json.dumps(output,indent=2).encode()
    if len(data)>65536:raise ValueError('Capability report too large')
    atomic_write(REGISTRATION,data)

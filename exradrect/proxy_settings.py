"""Explicit defaults for new UI profiles and proxy-bound settings."""
from .appearance import palette


def new_environment(environment=None, *, browser=None, randomize=False):
    from .native_persona import capabilities

    available = capabilities(browser) if browser else set()
    defaults = {
        'timezone_mode': 'proxy',
        'geolocation_mode': 'proxy',
        'geolocation_permission': 'ask',
        'languages_mode': 'proxy',
        'ui_language_mode': 'language',
        'screen': {'width': 1920, 'height': 1080, 'scale': 1},
        'webgpu_mode': 'webgl',
    }
    gpu_available = {'webgl_info', 'webgpu_info'} <= available
    if randomize and {'cpu_native', 'identity_native'} <= available:
        from .fingerprint_model import random_environment
        from .platform_win import file_version

        version = file_version(browser)
        try:
            defaults.update(random_environment(version, native='device_memory' in available, emulate_gpu=gpu_available))
        except ValueError:
            pass
    if gpu_available:
        defaults.setdefault('gpu', 'amd_radeon_610m')
    defaults.pop('dnt', None)
    if 'media_synthetic' in available:
        defaults['media'] = 'synthetic'
    if 'voices_filtered' in available:
        from secrets import token_hex

        defaults.update(voice_language='ru', privacy_seed=token_hex(16))
    return {**defaults, **(environment or {})}


def bind_ip_environment(environment):
    result=dict(environment)
    for key in ('timezone','geolocation','languages','ui_language'):result.pop(key,None)
    result.update(timezone_mode='proxy',geolocation_mode='proxy',languages_mode='proxy',ui_language_mode='language')
    return result


def keep_webrtc_compatible(config):
    environment = config.get('environment') or {}
    if environment.get('webrtc') == 'socks5_udp' and (config.get('proxy') or {}).get('scheme') != 'socks5':
        config['environment'] = {key: value for key, value in environment.items() if key != 'webrtc'}


def assignment_options(parent, browser):
    import tkinter as tk
    from tkinter import ttk
    from .native_persona import capabilities
    tr=getattr(parent._root(),'extrad_translate',str)
    frame=ttk.LabelFrame(parent,text=tr('Настройки при назначении прокси'),padding=10)
    frame.pack(fill='x',pady=10)
    sync=tk.BooleanVar(frame,value=True);mode=tk.StringVar(frame,value=tr('Без прямого UDP — любой прокси'))
    ttk.Checkbutton(frame,text=tr('Часовой пояс, геолокация и языки по выходному IP'),variable=sync).pack(anchor='w')
    choices={tr('Без прямого UDP — любой прокси'):'protected'}
    if 'webrtc_socks5_udp' in capabilities(browser):
        choices[tr('Прокси UDP — SOCKS5 с UDP ASSOCIATE')]='socks5_udp'
    choices[tr('Сохранить текущий режим WebRTC')]=None
    ttk.Combobox(frame,textvariable=mode,values=list(choices),state='readonly',width=46).pack(fill='x',pady=6)
    ttk.Label(frame,text=tr('Без прямого UDP: STUN-IP может отсутствовать. Прокси UDP: отказ сервера остановит запуск.'),
        wraplength=530,foreground=palette(frame).muted).pack(anchor='w')
    return lambda:dict(ip_settings=sync.get(),webrtc_mode=choices[mode.get()])

"""Experimental profile environment settings, separate from native GPU/audio APIs."""
import json
import re
from pathlib import Path
from .archives import atomic_write


def validate_environment(value):
    if isinstance(value, dict) and 'hardware_sample' in value:
        value = dict(value)
        value.pop('hardware_sample')  # Retain saved settings from the measured-sample editor.
    if not isinstance(value,dict) or set(value)-{'languages','languages_mode','timezone','timezone_mode','cpu','screen','identity','dnt','geolocation','geolocation_mode','geolocation_permission','device_memory','gpu','webgpu_mode','ui_language','ui_language_mode','hardware_acceleration','extra_args','privacy_seed','audio_noise','font_policy','voice_language','media','canvas_noise','webrtc','webrtc_mask_ip'}:
        raise ValueError('Неизвестные настройки отпечатка.')
    value=json.loads(json.dumps(value))
    if 'timezone_mode' in value and value['timezone_mode'] not in ('proxy','device'):raise ValueError('Режим пояса: proxy или device; ручной пояс задаётся отдельно.')
    for key,allowed in [('languages_mode',('proxy','device')),('geolocation_mode',('proxy','device','blocked')),('geolocation_permission',('ask','allow')),('ui_language_mode',('language','device')),('webgpu_mode',('webgl','real','disabled'))]:
        if key in value and value[key] not in allowed:raise ValueError('Некорректный режим: '+key)
    if 'ui_language' in value and (not isinstance(value['ui_language'],str) or not re.fullmatch(r'[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}',value['ui_language'])):raise ValueError('Укажите язык интерфейса, например ru или en-US.')
    if 'hardware_acceleration' in value and value['hardware_acceleration'] is not False:raise ValueError('Поддерживаются штатное ускорение или явное отключение.')
    if 'extra_args' in value:
        allowed={'--disable-notifications','--mute-audio','--hide-scrollbars','--blink-settings=imagesEnabled=false','--blink-settings=imagesEnabled=true'}
        if not isinstance(value['extra_args'],list) or len(value['extra_args'])>5 or any(not isinstance(arg,str) or arg not in allowed for arg in value['extra_args']) or len(value['extra_args'])!=len(set(value['extra_args'])):raise ValueError('Аргументы: допустимы disable-notifications, mute-audio, hide-scrollbars и blink-settings=imagesEnabled=true/false; каждый один раз.')
    if 'privacy_seed' in value and (not isinstance(value['privacy_seed'],str) or not re.fullmatch(r'[0-9a-f]{32}',value['privacy_seed'])):
        raise ValueError('Некорректный seed приватности.')
    if 'audio_noise' in value and type(value['audio_noise']) is not bool:raise ValueError('Аудио: ожидается переключатель шума.')
    if 'canvas_noise' in value and type(value['canvas_noise']) is not bool:raise ValueError('Canvas: ожидается переключатель шума.')
    if 'webrtc' in value and value['webrtc'] not in ('socks5_udp','real','spoof','disabled'):raise ValueError('WebRTC: поддерживаются реальные данные или SOCKS5 UDP gateway.')
    if 'webrtc_mask_ip' in value:
        import ipaddress
        try:
            if not ipaddress.ip_address(value['webrtc_mask_ip']).is_global:raise ValueError()
        except (ValueError,TypeError):raise ValueError('WebRTC: нужен публичный IP.') from None
    if 'voice_language' in value and (not isinstance(value['voice_language'],str) or not re.fullmatch(r'[a-z]{2}',value['voice_language'])):
        raise ValueError('Голоса: код языка из двух строчных букв, например ru или en.')
    if (value.get('audio_noise') or value.get('canvas_noise') or 'voice_language' in value) and 'privacy_seed' not in value:
        raise ValueError('Для Canvas, аудио и голосов нужен сохраняемый seed приватности.')
    if 'font_policy' in value and value['font_policy']!='windows-core':raise ValueError('Поддерживается только ограничение шрифтов Windows core.')
    if 'media' in value and value['media']!='synthetic':raise ValueError('Медиа: поддерживаются только штатные или синтетические тестовые устройства.')
    if 'device_memory' in value and (type(value['device_memory']) is not int or value['device_memory'] not in (2,4,8,16,32)):
        raise ValueError('Память для этого Chromium: 2, 4, 8, 16 или 32 ГБ.')
    if 'gpu' in value:
        from .native_persona import GPU_PRESETS
        if not isinstance(value['gpu'],str) or value['gpu'] not in GPU_PRESETS:raise ValueError('Выберите видеокарту из списка.')
        preset=GPU_PRESETS[value['gpu']]
        if 'cpu' in value and value['cpu'] not in preset['cpu']:raise ValueError('CPU не соответствует выбранному набору GPU.')
        if 'device_memory' in value and value['device_memory'] not in preset['memory']:raise ValueError('Память не соответствует выбранному набору GPU.')
    if 'identity' in value:
        identity=value['identity']
        if not isinstance(identity,dict) or set(identity)!={'platform','browser_major','seed'}:
            raise ValueError('Некорректный набор идентичности профиля.')
        if identity['platform'] not in ('Windows 10','Windows 11') or type(identity['browser_major']) is not int or not 100<=identity['browser_major']<=999:
            raise ValueError('Поддерживается эмуляция Windows 10/11 с текущим Chromium.')
        if not isinstance(identity['seed'],str) or not re.fullmatch(r'[0-9a-f]{32}',identity['seed']):
            raise ValueError('Некорректный идентификатор отпечатка.')
    if 'dnt' in value and type(value['dnt']) is not bool:raise ValueError('Do Not Track: только включено/выключено.')
    if 'geolocation' in value:
        geo=value['geolocation']
        if not isinstance(geo,dict) or set(geo)!={'latitude','longitude','accuracy'}:raise ValueError('Геолокация: широта, долгота и точность в метрах.')
        for key,low,high in [('latitude',-90,90),('longitude',-180,180),('accuracy',0,1000000)]:
            if type(geo[key]) not in (int,float) or not low<=geo[key]<=high:raise ValueError('Некорректные координаты или точность геолокации.')
    if 'languages' in value:
        languages=value['languages']
        if not isinstance(languages,list) or not 1<=len(languages)<=10 or any(
            not isinstance(lang,str) or not re.fullmatch(r'[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}',lang) for lang in languages):
            raise ValueError('Языки: от 1 до 10 кодов, например en-US, en.')
        if len(set(languages))!=len(languages): raise ValueError('Языки не должны повторяться.')
    if 'timezone' in value:
        zone=value['timezone']
        if not isinstance(zone,str) or len(zone)>80 or not re.fullmatch(r'(?:UTC|[A-Za-z_+-]+(?:/[A-Za-z0-9_+-]+){1,2})',zone):
            raise ValueError('Часовой пояс: идентификатор IANA, например Europe/London.')
    if 'cpu' in value and (type(value['cpu']) is not int or not 1<=value['cpu']<=128):
        raise ValueError('Количество потоков CPU: целое число от 1 до 128.')
    if 'screen' in value:
        screen=value['screen']
        if not isinstance(screen,dict) or set(screen)!={'width','height','scale'}:
            raise ValueError('Экран: width, height, scale.')
        if any(type(screen[key]) is not int or not low<=screen[key]<=high for key,low,high in [('width',800,7680),('height',600,4320)]):
            raise ValueError('Экран: ширина 800–7680, высота 600–4320.')
        if type(screen['scale']) not in (int,float) or not 0.5<=screen['scale']<=4:
            raise ValueError('Масштаб экрана: от 0.5 до 4.')
    return value


def commands(environment):
    env=validate_environment(environment); result=[]
    if 'timezone' in env and env.get('timezone_mode')!='device': result.append(('Emulation.setTimezoneOverride',{'timezoneId':env['timezone']}))
    if 'cpu' in env: result.append(('Emulation.setHardwareConcurrencyOverride',{'hardwareConcurrency':env['cpu']}))
    if 'geolocation' in env: result.append(('Emulation.setGeolocationOverride',env['geolocation']))
    if 'screen' in env:
        screen=env['screen']
        result.append(('Emulation.setDeviceMetricsOverride',{'width':0,'height':0,'mobile':False,
            'deviceScaleFactor':screen['scale'],'screenWidth':screen['width'],'screenHeight':screen['height']}))
    return result


def prepare_webrtc_policy(directory, environment):
    """Persist the routing preference read by Chrome's renderer."""
    folder = Path(directory)/'Default'
    prefs = folder/'Preferences'
    for path in (folder, prefs):
        if path.is_symlink() or path.is_junction():
            raise ValueError('Ссылка вместо настроек профиля запрещена.')
    policy = 'default' if environment.get('webrtc') == 'real' else 'disable_non_proxied_udp'
    try:
        if prefs.exists() and prefs.stat().st_size > 16*1024*1024:
            raise ValueError()
        data = json.loads(prefs.read_text(encoding='utf-8')) if prefs.exists() else {}
        if not isinstance(data, dict) or not isinstance(data.get('webrtc', {}), dict):
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError('Не удалось прочитать настройки WebRTC. Исходный Preferences не перезаписан.') from None
    settings = data.setdefault('webrtc', {})
    if settings.get('ip_handling_policy') != policy:
        settings['ip_handling_policy'] = policy
        folder.mkdir(exist_ok=True)
        atomic_write(prefs, json.dumps(data, ensure_ascii=False).encode())


def prepare_languages(directory, environment):
    """Merge only managed language prefs; restore originals when mode is cleared."""
    directory=Path(directory)
    folder=directory/'Default'; prefs=folder/'Preferences'; backup=directory/'exradrect-language-original.json'
    for path in (folder,prefs,backup):
        if path.is_symlink() or path.is_junction(): raise ValueError('Ссылка вместо настроек профиля запрещена.')
    environment=validate_environment(environment)
    languages=environment.get('languages')
    if languages is None and 'dnt' not in environment and not backup.exists(): return
    if prefs.exists() and prefs.stat().st_size>16*1024*1024: raise ValueError('Файл Preferences слишком большой.')
    try:
        data=json.loads(prefs.read_text(encoding='utf-8')) if prefs.exists() else {}
        if not isinstance(data,dict) or not isinstance(data.get('intl',{}),dict): raise ValueError()
        had_intl='intl' in data
        intl=data.setdefault('intl',{})
        keys=('accept_languages','selected_languages')
        if backup.exists() and backup.stat().st_size>65536:raise ValueError()
        if languages is not None or 'dnt' in environment:
            if not backup.exists():
                original={key:{'present':key in intl,'value':intl.get(key)} for key in keys}
                original['dnt']={'present':'enable_do_not_track' in data,'value':data.get('enable_do_not_track')}
                original['_intl_present']=had_intl
                atomic_write(backup,json.dumps(original).encode())
            original=json.loads(backup.read_text(encoding='utf-8'))
            for key in keys:
                if languages is not None:intl[key]=','.join(languages)
                elif original[key]['present']:intl[key]=original[key]['value']
                else:intl.pop(key,None)
            if 'dnt' in environment:data['enable_do_not_track']=environment['dnt']
            elif 'dnt' in original:
                if original['dnt']['present']:data['enable_do_not_track']=original['dnt']['value']
                else:data.pop('enable_do_not_track',None)
        else:
            if backup.stat().st_size>65536: raise ValueError()
            original=json.loads(backup.read_text(encoding='utf-8'))
            if set(original)-set(keys)-{'dnt','_intl_present'} or not set(keys)<=set(original): raise ValueError()
            for key in keys:
                if type(original[key]['present']) is not bool: raise ValueError()
                if original[key]['present']: intl[key]=original[key]['value']
                else: intl.pop(key,None)
            if 'dnt' in original:
                if original['dnt']['present']:data['enable_do_not_track']=original['dnt']['value']
                else:data.pop('enable_do_not_track',None)
        if languages is None and original.get('_intl_present') is False and not intl:data.pop('intl',None)
        folder.mkdir(exist_ok=True)
        atomic_write(prefs,json.dumps(data,ensure_ascii=False).encode())
        if languages is None and 'dnt' not in environment: backup.unlink()
    except (ValueError,TypeError,KeyError):
        raise ValueError('Не удалось прочитать настройки языка. Исходный Preferences не перезаписан.') from None

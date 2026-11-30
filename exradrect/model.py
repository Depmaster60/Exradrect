import ipaddress
import json
import re
import uuid
from urllib.parse import urlsplit

DEFAULT = {'schema': 1, 'name': 'Новый профиль', 'description': '', 'tags': [],
           'folder': '', 'label': '', 'device_name': '', 'mac_address': '', 'environment': {}, 'proxy': None,
           'start_pages': ['https://www.google.com/'], 'extensions': [], 'storage': 'local',
           'dns_server':'','blocked_domains':[]}


def validate(value):
    # Profiles saved by the briefly shipped measurement catalog may still carry its reference.
    if isinstance(value, dict) and 'hardware_id' in value:
        reference = value['hardware_id']
        if isinstance(reference, str) and re.fullmatch(r'[0-9a-f]{64}', reference):
            value = {key: item for key, item in value.items() if key != 'hardware_id'}
    if not isinstance(value, dict) or set(value) - set(DEFAULT):
        raise ValueError('Неизвестные поля конфигурации.')
    cfg = json.loads(json.dumps(DEFAULT))
    cfg.update(value)
    from .profile_resolver import server_url
    from .manager_settings import domain_list
    cfg['dns_server']=server_url(cfg['dns_server'])
    if not isinstance(cfg['blocked_domains'],list):raise ValueError('Некорректный список доменов.')
    cfg['blocked_domains']=list(domain_list(cfg['blocked_domains']))
    if type(cfg['schema']) is not int or cfg['schema'] != 1:
        raise ValueError('Неподдерживаемая версия конфигурации.')
    for field, limit in [('name', 120), ('description', 2000), ('folder', 120), ('label', 80)]:
        if not isinstance(cfg[field], str) or len(cfg[field]) > limit or '\x00' in cfg[field]:
            raise ValueError('Некорректное текстовое поле: ' + field)
    name = cfg['device_name']
    if not isinstance(name, str) or len(name) > 63 or (name and not name.isprintable()):
        raise ValueError('Имя устройства: до 63 печатных символов.')
    address = cfg['mac_address']
    if not isinstance(address, str) or (address and not re.fullmatch(
            r'(?:[0-9a-fA-F]{12}|[0-9a-fA-F]{2}([:-])[0-9a-fA-F]{2}(?:\1[0-9a-fA-F]{2}){4})', address)):
        raise ValueError('Введите шесть пар шестнадцатеричных цифр, например 02:1A:2B:3C:4D:5E.')
    if address:
        digits = address.replace('-', '').replace(':', '').upper()
        cfg['mac_address'] = ':'.join(digits[i:i+2] for i in range(0,12,2))
    if not cfg['name'].strip():
        raise ValueError('Укажите название.')
    if not isinstance(cfg['tags'], list) or len(cfg['tags']) > 30 or any(
            not isinstance(t, str) or len(t) > 80 for t in cfg['tags']):
        raise ValueError('Некорректные теги.')
    from .environment import validate_environment
    cfg['environment']=validate_environment(cfg['environment'])
    if cfg['extensions'] != [] or cfg['storage'] != 'local':
        raise ValueError('Управляемые расширения и облако пока не поддерживаются.')
    pages = cfg['start_pages']
    if not isinstance(pages, list) or not 1 <= len(pages) <= 10:
        raise ValueError('Нужно от 1 до 10 стартовых страниц.')
    for url in pages:
        if not isinstance(url, str) or len(url) > 2048:
            raise ValueError('Некорректный адрес.')
        p = urlsplit(url)
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
            raise ValueError('Стартовые страницы: только HTTP(S), без логинов в URL.')
        if any(ord(c) < 32 for c in url):
            raise ValueError('Управляющие символы в URL запрещены.')
    proxy = cfg['proxy']
    if proxy is not None:
        if not isinstance(proxy, dict) or set(proxy) != {'scheme', 'host', 'port', 'auth'}:
            raise ValueError('Прокси: ожидаются scheme, host, port, auth; секреты не импортируются.')
        if proxy['scheme'] not in ('http', 'https', 'socks4', 'socks5') or proxy['auth'] not in ('none','managed'):
            raise ValueError('Некорректный протокол или способ авторизации прокси.')
        if type(proxy['port']) is not int or not 1 <= proxy['port'] <= 65535:
            raise ValueError('Порт должен быть от 1 до 65535.')
        host = proxy['host']
        if not isinstance(host, str) or not host or len(host) > 253:
            raise ValueError('Некорректный адрес прокси.')
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            if re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}', host):
                raise ValueError('Некорректный IPv4-адрес прокси.') from None
            if not all(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', label)
                       for label in host.split('.')):
                raise ValueError('Адрес прокси должен быть IP или DNS-именем без URL/пароля.')
        else:
            zone = getattr(address, 'scope_id', None)
            if zone and not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', zone):
                raise ValueError('Некорректная зона IPv6-адреса прокси.')
    return cfg


def valid_id(value):
    if not isinstance(value, str):
        raise ValueError('UUID должен быть строкой.')
    if str(uuid.UUID(value)) != value:
        raise ValueError('Некорректный UUID.')
    return value


def proxy_uri(proxy):
    host = proxy['host']
    if ':' in host:
        host = '[' + host + ']'
    return f"{proxy['scheme']}://{host}:{proxy['port']}"


def browser_arguments(directory, cfg, relay_proxy=None, webrtc_udp_port=None):
    cfg = validate(cfg)
    env=cfg['environment']
    args = ['--user-data-dir=' + str(directory), '--no-first-run', '--no-default-browser-check',
            '--disable-background-mode', '--disable-quic',
            '--force-webrtc-ip-handling-policy='+('default' if env.get('webrtc')=='real' else 'disable_non_proxied_udp')]
    proxy=cfg['proxy']
    if relay_proxy is not None:
        validate({'proxy':relay_proxy})
        if relay_proxy['host']!='127.0.0.1' or relay_proxy['scheme']!='socks5' or relay_proxy['auth']!='none':
            raise ValueError('Некорректный локальный адаптер прокси.')
        proxy=relay_proxy
    elif proxy and proxy_requires_relay(proxy):
        raise ValueError('Для этого прокси требуется работающий локальный адаптер.')
    if proxy:
        args += ['--proxy-server=' + proxy_uri(proxy), '--proxy-bypass-list=<-loopback>']
        # URL proxying alone leaves independent Chromium hostname lookups enabled.
        # Resolve only the next hop locally. Site names travel to the selected route.
        args.append('--host-resolver-rules=MAP * ^NOTFOUND, EXCLUDE ' + proxy['host'])
    else:
        args += ['--no-proxy-server']
    env=cfg['environment']
    if env.get('webrtc')=='socks5_udp':
        if not cfg['proxy'] or cfg['proxy']['scheme']!='socks5':raise ValueError('WebRTC UDP требует назначенный SOCKS5-прокси.')
        if type(webrtc_udp_port) is not int or not 1<=webrtc_udp_port<=65535:raise ValueError('WebRTC UDP gateway ещё не запущен.')
        args.append('--exradrect-webrtc-udp-port='+str(webrtc_udp_port))
    from .native_persona import native_arguments
    args+=native_arguments(env)
    if env.get('ui_language'):args+=['--lang='+env['ui_language']]
    elif env.get('languages') and env.get('ui_language_mode')!='device':
        locale=env['languages'][0]
        if env.get('languages_mode')=='proxy' and not locale.startswith('en-'):locale=locale.split('-')[0]
        args+=['--lang='+locale]
    if env.get('webgpu_mode')=='disabled':args+=['--disable-blink-features=WebGPU']
    if env.get('hardware_acceleration') is False:args+=['--disable-gpu']
    args+=env.get('extra_args',[])
    if env.get('screen'):
        screen=env['screen']; args+=['--window-size='+str(min(screen['width'],1280))+','+str(min(screen['height'],800))]
    return args + cfg['start_pages']


def proxy_requires_relay(proxy):
    # Chromium proxy URIs do not support IPv6 zone IDs. The Windows socket
    # adapter can connect to a scoped upstream without putting a zone in a URI.
    return proxy['auth'] == 'managed' or proxy['scheme'] in ('https', 'socks4') or '%' in proxy['host']

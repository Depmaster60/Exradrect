"""Explicit IP locale lookup: assigned proxy first, otherwise OS network route."""
import http.client
import ipaddress
import json
import socket
import ssl
import time
from .environment import validate_environment
from .model import validate
from .proxy_check import ProxyFailure,http_tunnel,socks_tunnel

GEO_HOST='ipwho.is'
GEO_FIELDS='success,ip,country,country_code,region,city,timezone.id,latitude,longitude'
# A suggested language for a country, not detection of the user's language.
COUNTRY_LOCALES={
    'US':'en-US','GB':'en-GB','CA':'en-CA','AU':'en-AU','NZ':'en-NZ',
    'IE':'en-IE','DE':'de-DE','AT':'de-AT','CH':'de-CH','FR':'fr-FR',
    'BE':'fr-BE','ES':'es-ES','MX':'es-MX','AR':'es-AR','BR':'pt-BR',
    'PT':'pt-PT','IT':'it-IT','NL':'nl-NL','PL':'pl-PL','CZ':'cs-CZ',
    'RU':'ru-RU','UA':'uk-UA','KZ':'ru-KZ','TR':'tr-TR','IL':'he-IL',
    'JP':'ja-JP','KR':'ko-KR','CN':'zh-CN','TW':'zh-TW','HK':'zh-HK',
    'IN':'hi-IN','ID':'id-ID','TH':'th-TH','VN':'vi-VN','SG':'en-SG',
    'SE':'sv-SE','NO':'nb-NO','DK':'da-DK','FI':'fi-FI','RO':'ro-RO',
    'GR':'el-GR','HU':'hu-HU','BG':'bg-BG','AE':'ar-AE','SA':'ar-SA','EE':'et-EE',
}


def needs_timezone_lookup(cfg):
    env=cfg['environment']
    return env.get('webrtc')=='spoof' or any(env.get(key)=='proxy' for key in ('timezone_mode','languages_mode','geolocation_mode'))


def profile_proxy(store,pid,endpoint):
    if endpoint is None:return None
    if endpoint['auth']=='managed':
        from .proxy_vault import load_proxy
        return load_proxy(store,pid,endpoint)
    from .proxy_check import ProxyInput
    return ProxyInput(endpoint['scheme'],endpoint['host'],endpoint['port'])


def effective_environment(cfg,result=None):
    env=validate_environment(cfg['environment'])
    if env.get('timezone_mode')=='device':
        env.pop('timezone',None)
    elif env.get('timezone_mode')=='proxy':
        if result is None:raise ValueError('Часовой пояс выходного IP ещё не определён.')
        try:
            if not ipaddress.ip_address(result['external_ip']).is_global:raise ValueError()
            env['timezone']=result['environment']['timezone']
        except (KeyError,ValueError,TypeError):raise ValueError('Не удалось определить часовой пояс выходного IP. Запуск остановлен.') from None
    for field,mode in [('languages','languages_mode'),('geolocation','geolocation_mode')]:
        if env.get(mode) in ('device','blocked'):env.pop(field,None)
        elif env.get(mode)=='proxy':
            try:
                if not result or not ipaddress.ip_address(result['external_ip']).is_global:raise ValueError()
                env[field]=result['geolocation'] if field=='geolocation' else result['environment']['languages']
            except (KeyError,ValueError,TypeError):raise ValueError('GeoIP не вернул '+('язык страны' if field=='languages' else 'координаты')+'. Запуск остановлен.') from None
    if env.get('webrtc')=='spoof':
        try:
            if not result or not ipaddress.ip_address(result['external_ip']).is_global:raise ValueError()
            env['webrtc_mask_ip']=result['external_ip']
        except (ValueError,KeyError,TypeError):raise ValueError('Не определён выходной IP для подмены WebRTC.') from None
    else:env.pop('webrtc_mask_ip',None)
    return validate_environment(env)


def parse_geo(payload):
    try:
        if not isinstance(payload,dict) or payload.get('success') is not True:raise ValueError()
        address=ipaddress.ip_address(payload['ip'])
        if not address.is_global:raise ValueError()
        country=payload['country_code']
        if not isinstance(country,str) or len(country)!=2 or not country.isascii() or not country.isalpha() or country!=country.upper():raise ValueError()
        environment={'timezone':payload['timezone']['id']}
        locale=COUNTRY_LOCALES.get(country)
        if locale:environment['languages']=list(dict.fromkeys([locale,locale.split('-')[0],'en-US','en']))
        # IP geolocation is approximate; do not report street-level accuracy.
        coordinates={'latitude':payload['latitude'],'longitude':payload['longitude'],'accuracy':100000}
        validate_environment({**environment,'geolocation':coordinates})
        return {'external_ip':str(address),'country':country,'environment':environment,
                'country_name':str(payload.get('country') or '')[:120],
                'region':str(payload.get('region') or '')[:120], 'city':str(payload.get('city') or '')[:120],
                'geolocation':coordinates,'source':'https://ipwho.is/',
                'scope':'country-based suggested language; browser routing not verified'}
    except (ValueError,KeyError,TypeError):
        raise ValueError('GeoIP вернул неполные или некорректные данные. Настройки не изменены.') from None


def resolve_proxy_geo(proxy,timeout=10,*,address=''):
    if proxy is None:raise ValueError('Сначала назначьте HTTP/SOCKS5-прокси этому профилю.')
    validate({'proxy':proxy.public()})
    if proxy.scheme=='https':
        from .proxy_relay import AuthProxyRelay
        from .proxy_check import ProxyInput
        relay=AuthProxyRelay(proxy)
        try:
            result=_fetch_geo(ProxyInput('socks5','127.0.0.1',relay.endpoint['port']),timeout,address=address)
            result['route']='proxy';return result
        finally:relay.close()
    if proxy.scheme not in ('http','socks4','socks5'):raise ValueError('GeoIP поддерживает HTTP, HTTPS, SOCKS4 и SOCKS5.')
    return _fetch_geo(proxy,timeout,address=address)


def resolve_connection_geo(proxy,timeout=10):
    # One route per launch. An assigned proxy failure never retries directly.
    return resolve_proxy_geo(proxy,timeout) if proxy is not None else _fetch_geo(None,timeout)


def diagnose_proxy(proxy):
    """Confirm the exit address before associating it with optional GeoIP data."""
    from .proxy_check import check_proxy
    result=check_proxy(proxy)
    if result.get('ok'):
        try:
            geo=resolve_proxy_geo(proxy,address=result['external_ip'])
            if geo['external_ip']==result['external_ip']:
                result.update(country_code=geo['country'],country=geo.get('country_name',''),
                              region=geo.get('region',''),city=geo.get('city',''))
            else:
                result['geo_status']='Геосервис недоступен'
        except (OSError,ValueError):
            result['geo_status']='Геосервис недоступен'
    result['checked_at']=time.time()
    return result


def _fetch_geo(proxy,timeout,*,address=''):
    if address:
        requested = ipaddress.ip_address(address)
        if not requested.is_global or getattr(requested,'scope_id',None):
            raise ValueError('GeoIP вернул неполные или некорректные данные. Настройки не изменены.')
        address = str(requested)
    path = f'/{address}?fields={GEO_FIELDS}'
    connection=None
    try:
        # Resolve/connect only to the upstream. The destination hostname is
        # forwarded to it by CONNECT / SOCKS5 domain addressing.
        endpoint=(proxy.host,proxy.port) if proxy is not None else (GEO_HOST,443)
        connection=socket.create_connection(endpoint,timeout=timeout)
        if proxy is not None:
            if proxy.scheme=='http':http_tunnel(connection,proxy,{},GEO_HOST,443)
            else:socks_tunnel(connection,proxy,{},GEO_HOST,443)
        connection=ssl.create_default_context().wrap_socket(connection,server_hostname=GEO_HOST)
        connection.sendall(('GET '+path+' HTTP/1.1\r\nHost: '+GEO_HOST+
                            '\r\nAccept: application/json\r\nConnection: close\r\n\r\n').encode('ascii'))
        response=http.client.HTTPResponse(connection)
        try:
            response.begin()
            if response.status!=200:raise ValueError('GeoIP недоступен (HTTP '+str(response.status)+'). Настройки не изменены.')
            body=response.read(32769)
            if len(body)>32768:raise ValueError('Ответ GeoIP слишком большой. Настройки не изменены.')
        finally:response.close()
        try:payload=json.loads(body)
        except (ValueError,UnicodeError):raise ValueError('Некорректный ответ GeoIP. Настройки не изменены.') from None
        result=parse_geo(payload);result['route']='proxy' if proxy is not None else 'system';result['checked_at']=time.time()
        return result
    except ssl.SSLCertVerificationError:
        raise ValueError('Сертификат GeoIP не прошёл проверку. Другой маршрут не использовался.') from None
    except (OSError,ProxyFailure,http.client.HTTPException):
        raise ValueError('Не удалось получить GeoIP '+('через назначенный прокси' if proxy is not None else 'через текущее подключение/VPN')+'. Другой маршрут не использовался.') from None
    finally:
        if connection is not None:connection.close()

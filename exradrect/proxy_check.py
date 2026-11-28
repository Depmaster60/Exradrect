"""Authenticated HTTP CONNECT / SOCKS5 diagnostics, separate from browser routing."""
import base64
from dataclasses import dataclass, field
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from urllib.parse import urlsplit, unquote
from .model import validate, proxy_uri

TEST_HOST = 'api64.ipify.org'
IPV4_TEST_HOST = 'api.ipify.org'


def ip_version(address):
    try:
        return ipaddress.ip_address(address).version if address else None
    except ValueError:
        return None


@dataclass(frozen=True)
class ProxyInput:
    scheme: str
    host: str
    port: int
    username: str = field(default='', repr=False)
    password: str = field(default='', repr=False)

    def public(self):
        return {'scheme':self.scheme,'host':self.host,'port':self.port,'auth':'none'}

    def identity(self):
        try:
            host = str(ipaddress.ip_address(self.host))
        except ValueError:
            host = self.host.lower()
        return self.scheme, host, self.port, self.username, self.password


def _with_ipv6_brackets(raw):
    """Normalize a pasted authority with a final decimal port."""
    authority = raw.removesuffix('/')
    userinfo, separator, endpoint = authority.rpartition('@')
    host, colon, port = endpoint.rpartition(':')
    if not colon or not re.fullmatch(r'[0-9]+', port) or ip_version(host) != 6:
        return raw
    return f'{userinfo}{separator}[{host}]:{port}' + raw[len(authority):]


def _legacy_ipv6_fields(raw):
    for match in reversed(list(re.finditer(r'(?=:([0-9]+):([^:@/\[\]]*):)', raw))):
        host = raw[:match.start()]
        if ip_version(host) == 6:
            port, username = match.groups()
            return f'[{host}]', port, username, raw[match.end(2)+1:]
    return None


def parse_proxy(raw, scheme='http', username='', password=''):
    """Accept host:port:user:password or URL; never echo invalid input."""
    if not isinstance(raw,str) or len(raw)>4096:
        raise ValueError('Некорректная строка прокси.')
    raw=raw.strip().lstrip('\ufeff').strip()
    if any(ord(c)<32 for c in raw):
        raise ValueError('Некорректная строка прокси.')
    prefix=re.match(r'^([A-Za-z][A-Za-z0-9+.-]*)://',raw)
    if prefix:
        scheme=prefix[1].lower()
        raw=raw[prefix.end():]
    protocol='socks5' if scheme=='socks5h' else scheme
    if protocol not in ('http','https','socks4','socks5'):
        raise ValueError('Выберите протокол HTTP, HTTPS, SOCKS4 или SOCKS5.')
    legacy = re.fullmatch(r'(\[[^\]]+\]|[^:@/\[\]]+):(\d+):([^:@]*):(.*)', raw)
    fields = legacy.groups() if legacy and (not prefix or '@' not in raw) else None
    if fields is None or re.fullmatch(r'[a-fA-F0-9]{1,4}', fields[0]):
        normalized = _with_ipv6_brackets(raw)
        fields = (_legacy_ipv6_fields(raw) or fields) if normalized == raw else None
        raw = normalized
    if fields:
        if username or password:raise ValueError('Укажите учётные данные один раз.')
        host,port,username,password=fields
        raw=host+':'+port
    try:
        parsed=urlsplit(protocol+'://'+raw)
    except ValueError:
        raise ValueError('Проверьте адрес. IPv6 указывается в квадратных скобках.') from None
    try:
        port=parsed.port
    except ValueError:
        raise ValueError('Укажите порт числом от 1 до 65535. Для IPv6 используйте [адрес]:порт.') from None
    if parsed.path not in ('','/') or parsed.query or parsed.fragment:
        raise ValueError('Укажите адрес сервера без пути, параметров и фрагмента URL.')
    authority = parsed.netloc.rpartition('@')[2]
    if authority.startswith('[') and not re.fullmatch(r'\[[^\[\]]+\]:[0-9]+', authority):
        raise ValueError('Проверьте адрес. IPv6 указывается в квадратных скобках.')
    validate({'proxy':{'scheme':protocol,'host':parsed.hostname,'port':port,'auth':'none'}})
    if parsed.username is not None:
        if username or password:raise ValueError('Укажите учётные данные один раз.')
        try:
            username = unquote(parsed.username, errors='strict')
            password = unquote(parsed.password or '', errors='strict')
        except UnicodeDecodeError:
            raise ValueError('Проверьте кодировку логина и пароля в URL.') from None
    host = parsed.hostname
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}', host):
            raise ValueError('Некорректный IPv4-адрес прокси.') from None
        if any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                           for label in host.split('.')):
            raise ValueError('Адрес прокси должен быть IP или DNS-именем без URL/пароля.') from None
    if not isinstance(username,str) or not isinstance(password,str):
        raise ValueError('Логин и пароль должны быть текстом.')
    if protocol=='socks4' and password:
        raise ValueError('SOCKS4 принимает только User ID. Проверьте протокол у поставщика прокси.')
    if protocol!='socks4' and bool(username)!=bool(password):
        raise ValueError('Для авторизации нужны и логин, и пароль.')
    if ':' in username or any(len(v.encode('utf-8',errors='surrogatepass'))>255 or not v.isprintable() for v in (username,password) if v):
        raise ValueError('Проверьте длину и символы учётных данных. Логин не должен содержать двоеточие.')
    return ProxyInput(protocol,parsed.hostname,port,username,password)


class ProxyFailure(Exception):
    def __init__(self, code):
        self.code=code


def exact(connection, length):
    result=bytearray()
    while len(result)<length:
        chunk=connection.recv(length-len(result))
        if not chunk: raise ProxyFailure('unexpected_eof')
        result.extend(chunk)
    return bytes(result)


def http_tunnel(connection, proxy, result, host=TEST_HOST, port=443):
    authority=('['+host+']' if ':' in host else host)+':'+str(port)
    if any(ord(c)<33 for c in authority): raise ProxyFailure('invalid_target')
    headers=f'CONNECT {authority} HTTP/1.1\r\nHost: {authority}\r\n'
    if proxy.username:
        token=base64.b64encode((proxy.username+':'+proxy.password).encode()).decode('ascii')
        headers+='Proxy-Authorization: Basic '+token+'\r\n'
    connection.sendall((headers+'\r\n').encode('ascii'))
    response=bytearray()
    while not response.endswith(b'\r\n\r\n'):
        if len(response)>=16384: raise ProxyFailure('proxy_headers_too_large')
        response.extend(exact(connection,1))
    try:
        version,status,*_=response.split(b'\r\n',1)[0].split(b' ')
        status=int(status)
        if version not in (b'HTTP/1.0',b'HTTP/1.1'): raise ValueError()
    except ValueError:
        raise ProxyFailure('invalid_http_proxy_response') from None
    result['proxy_http_status']=status
    if status==407:
        result['authentication']='rejected'
        raise ProxyFailure('proxy_auth_required_or_rejected')
    if status!=200: raise ProxyFailure('proxy_connect_rejected')
    result['authentication']='accepted' if proxy.username else 'not_required'


def socks_tunnel(connection, proxy, result, host=TEST_HOST, port=443):
    if proxy.scheme == 'socks4':
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            name = host.encode('idna')
            if not name or len(name)>253 or b'\0' in name:
                raise ProxyFailure('invalid_target')
            target = b'\0\0\0\1'
            suffix = name+b'\0'
        else:
            if address.version != 4:
                raise ProxyFailure('socks4_ipv6_unsupported')
            target, suffix = address.packed, b''
        if proxy.password:
            raise ProxyFailure('socks4_password_unsupported')
        connection.sendall(b'\x04\x01'+port.to_bytes(2,'big')+target+proxy.username.encode()+b'\0'+suffix)
        response = exact(connection,8)
        if response[:2] != b'\0\x5a':
            raise ProxyFailure('socks4_request_rejected')
        result['authentication']='accepted' if proxy.username else 'not_required'
        return
    method=2 if proxy.username else 0
    connection.sendall(bytes((5,1,method)))
    if exact(connection,2)!=bytes((5,method)):
        result['authentication']='rejected'
        raise ProxyFailure('socks_auth_method_rejected')
    if method==2:
        username=proxy.username.encode(); password=proxy.password.encode()
        connection.sendall(bytes((1,len(username)))+username+bytes((len(password),))+password)
        if exact(connection,2)!=b'\x01\x00':
            result['authentication']='rejected'
            raise ProxyFailure('socks_credentials_rejected')
        result['authentication']='accepted'
    else: result['authentication']='not_required'
    try:
        address=ipaddress.ip_address(host)
        encoded=bytes((1 if address.version==4 else 4,))+address.packed
    except ValueError:
        encoded_host=host.encode('idna')
        if not 1<=len(encoded_host)<=255: raise ProxyFailure('invalid_target')
        encoded=b'\x03'+bytes((len(encoded_host),))+encoded_host
    connection.sendall(b'\x05\x01\x00'+encoded+port.to_bytes(2,'big'))
    version,status,reserved,atyp=exact(connection,4)
    if version!=5 or reserved!=0: raise ProxyFailure('invalid_socks_response')
    if status: raise ProxyFailure('socks_connect_rejected')
    if atyp==1: exact(connection,4)
    elif atyp==4: exact(connection,16)
    elif atyp==3: exact(connection,exact(connection,1)[0])
    else: raise ProxyFailure('invalid_socks_address')
    exact(connection,2)


def check_proxy(proxy, timeout=8):
    """Query an IP endpoint through the proxy with certificate verification."""
    start = time.monotonic()
    host = IPV4_TEST_HOST if proxy.scheme == 'socks4' else TEST_HOST
    result = _check_endpoint(proxy, host, timeout)
    if host != IPV4_TEST_HOST and _should_retry_ipv4(result):
        result = _check_endpoint(proxy, IPV4_TEST_HOST, timeout)
    result['elapsed_ms'] = round((time.monotonic() - start) * 1000)
    return result


def _should_retry_ipv4(result):
    """Only retry failures that can depend on the destination's IP family."""
    code = result.get('error_code')
    return (
        code in ('proxy_connect_rejected', 'socks_connect_rejected')
        or (result.get('tunnel') == 'connected' and code in ('timeout', 'connection_failed', 'unexpected_eof'))
    )


def _check_endpoint(proxy, host, timeout):
    if proxy.scheme=='https':
        from .proxy_relay import AuthProxyRelay
        try:
            validate({'proxy': proxy.public()})
            relay = AuthProxyRelay(proxy)
        except ValueError:
            return {'ok': False, 'error_code': 'invalid_proxy'}
        except OSError:
            return {'ok': False, 'error_code': 'relay_unavailable'}
        try:
            local=ProxyInput('socks5','127.0.0.1',relay.endpoint['port'])
            result=_check_endpoint(local,host,timeout)
            result['proxy']=proxy_uri(proxy.public())
            result.update(relay.diagnostics)
            if not result['ok'] and relay.last_error_code:
                result['error_code'] = relay.last_error_code
            return result
        finally:relay.close()
    result={'proxy':proxy_uri(proxy.public()),'dns':'not_run','tcp':'not_run',
            'authentication':'not_run','tunnel':'not_run','target_tls':'not_run',
            'test_service':'not_run','external_ip':None,'ok':False,
            'scope':'manager request only; browser routing not verified'}
    connection=None; stage='tcp'
    try:
        validate({'proxy':proxy.public()})
        if proxy.scheme not in ('http','socks4','socks5'): raise ProxyFailure('unsupported_scheme')
        connection=socket.create_connection((proxy.host,proxy.port),timeout=timeout)
        result['dns']='resolved'; result['tcp']='connected'; stage='tunnel'
        if proxy.scheme=='http': http_tunnel(connection,proxy,result,host)
        else: socks_tunnel(connection,proxy,result,host)
        result['tunnel']='connected'; stage='target_tls'
        connection=ssl.create_default_context().wrap_socket(connection,server_hostname=host)
        result['target_tls']='certificate_verified'; stage='test_service'
        connection.sendall((f'GET /?format=json HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\nAccept: application/json\r\n\r\n').encode('ascii'))
        response=http.client.HTTPResponse(connection)
        try:
            response.begin(); result['service_http_status']=response.status
            if response.status!=200: raise ProxyFailure('test_service_http_error')
            data=response.read(4097)
            if len(data)>4096: raise ProxyFailure('test_service_response_too_large')
            payload=json.loads(data)
            if not isinstance(payload['ip'], str) or '%' in payload['ip']:
                raise ValueError()
            ip=str(ipaddress.ip_address(payload['ip']))
        finally: response.close()
        result.update(test_service='success',external_ip=ip,ok=True)
    except socket.gaierror as error:
        result.update(dns='failed',error_code='dns_failed',os_error=error.errno)
    except ProxyFailure as error:
        result['error_code']=error.code
        if result.get(stage)=='not_run': result[stage]='failed'
    except ssl.SSLCertVerificationError:
        result.update(target_tls='failed',error_code='tls_certificate_rejected')
    except (OSError,TimeoutError) as error:
        result[stage]='failed'; result['error_code']='timeout' if isinstance(error,TimeoutError) else 'connection_failed'
        result['os_error']=getattr(error,'winerror',None) or getattr(error,'errno',None)
    except (ValueError,KeyError,TypeError,http.client.HTTPException):
        result[stage]='failed'; result['error_code']='invalid_response'
    finally:
        if connection is not None: connection.close()
    return result

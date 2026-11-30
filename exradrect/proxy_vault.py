"""Per-profile DPAPI secrets, bound to the exact upstream endpoint."""
import json
from .platform_win import filesystem_path,protect,unprotect
from .model import valid_id
from .archives import atomic_write
from .proxy_check import ProxyInput


def secret_path(store,pid):
    valid_id(pid)
    folder=filesystem_path(store.root/'proxy-secrets')
    if folder.is_symlink() or folder.is_junction(): raise ValueError('Небезопасный каталог паролей прокси.')
    path=filesystem_path(folder/(pid+'.dpapi'))
    if path.is_symlink() or path.is_junction(): raise ValueError('Небезопасный файл пароля прокси.')
    return path


def encrypt_proxy(proxy, pid=None):
    owner = valid_id(pid) if pid is not None else 'backup'
    return protect(json.dumps({'version':2,'owner':owner,'scheme':proxy.scheme,'host':proxy.host,'port':proxy.port,
        'username':proxy.username,'password':proxy.password},ensure_ascii=False).encode())


def _decode_proxy(ciphertext, endpoint, pid):
    try:
        if not ciphertext or len(ciphertext)>65536: raise ValueError()
        data=json.loads(unprotect(ciphertext))
        legacy = data.get('version') == 1
        owner = valid_id(pid) if pid is not None else 'backup'
        if not legacy and (data.get('version') != 2 or data.get('owner') != owner):
            raise ValueError()
        if any(data.get(k)!=endpoint[k] for k in ('scheme','host','port')): raise ValueError()
        username,password=data['username'],data['password']
        if not isinstance(username,str) or not isinstance(password,str) or not username or (not password and endpoint['scheme']!='socks4'): raise ValueError()
        return ProxyInput(endpoint['scheme'],endpoint['host'],endpoint['port'],username,password), legacy
    except (OSError,ValueError,KeyError,RuntimeError,TypeError,AttributeError):
        raise ValueError('Пароль прокси отсутствует, недоступен или относится к другому адресу. Назначьте прокси заново.') from None


def decode_proxy(ciphertext, endpoint):
    """Decode the transfer copy inside an authenticated backup."""
    return _decode_proxy(ciphertext, endpoint, None)[0]


def load_proxy(store,pid,endpoint):
    path=secret_path(store,pid)
    try:
        with path.open('rb') as stream:
            ciphertext=stream.read(65537)
    except OSError:
        ciphertext=b''
    proxy, legacy = _decode_proxy(ciphertext, endpoint, pid)
    if legacy:
        atomic_write(path, encrypt_proxy(proxy, pid))
    return proxy


def assign_proxy(service,pid,proxy,use_auth=False,*,ip_settings=False,webrtc_mode=None):
    from .proxy_settings import keep_webrtc_compatible

    service.life.idle(pid)
    row=service.store.get(pid)
    if row['trashed'] is not None: raise ValueError('Восстановите профиль из корзины.')
    cfg=json.loads(row['config'])
    if webrtc_mode not in (None,'protected','socks5_udp'):raise ValueError('Неизвестный режим WebRTC.')
    if webrtc_mode=='socks5_udp' and (proxy is None or proxy.scheme!='socks5'):
        raise ValueError('«Прокси UDP» требует SOCKS5 с поддержкой UDP ASSOCIATE.')
    if proxy is not None:
        if ip_settings:
            from .proxy_settings import bind_ip_environment
            cfg['environment']=bind_ip_environment(cfg['environment'])
        if webrtc_mode=='protected':cfg['environment'].pop('webrtc',None)
        elif webrtc_mode is not None:cfg['environment']['webrtc']=webrtc_mode
    endpoint=proxy.public() if proxy is not None else None
    authenticated=bool(proxy and (use_auth or proxy.username))
    path=None; previous=None; encrypted=None
    if authenticated:
        endpoint['auth']='managed'
        if proxy.username:
            encrypted=encrypt_proxy(proxy, pid)  # Encrypt before changing metadata or creating a file.
            path=secret_path(service.store,pid)
            previous=path.read_bytes() if path.exists() else None
        else: load_proxy(service.store,pid,endpoint)
    cfg['proxy']=endpoint
    keep_webrtc_compatible(cfg)
    if encrypted is not None:
        path.parent.mkdir(exist_ok=True)
        atomic_write(path,encrypted)
    try: service.store.update(pid,cfg)
    except Exception:
        if encrypted is not None:
            if previous is None: path.unlink(missing_ok=True)
            else: atomic_write(path,previous)
        raise

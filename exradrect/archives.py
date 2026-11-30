"""Bounded, authenticated Windows-local backups; no extractall."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile
import uuid
import zipfile
from .model import validate
from .platform_win import filesystem_path, protect, unprotect
from .store import safe_tree

LIMIT = 128 * 1024 * 1024
MAGIC = b'EXRADRECT-DPAPI-1\n'


def atomic_write(path, data):
    path = filesystem_path(path)
    temporary = filesystem_path(path.with_name(path.name + '.' + str(uuid.uuid4()) + '.partial'))
    stream = temporary.open('xb')
    try:
        with stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def inspect_zip(data):
    if len(data) > LIMIT:
        raise ValueError('Архив больше лимита 128 МиБ.')
    z = zipfile.ZipFile(io.BytesIO(data))
    names, total = set(), 0
    reserved = {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}
    for info in z.infolist():
        name = info.filename
        if chr(92) in name:
            z.close(); raise ValueError('Обратная косая черта в архиве запрещена.')
        parts = PurePosixPath(name).parts
        if PurePosixPath(name).as_posix() != name:
            z.close(); raise ValueError('Неканонический путь в архиве.')
        if (not parts or name.startswith('/') or '\\' in name or ':' in name or
            any(p in ('.', '..') or p.endswith((' ', '.')) or p.split('.')[0].upper() in reserved for p in parts) or
            stat.S_ISLNK(info.external_attr >> 16) or name.lower() in names or info.is_dir()):
            z.close(); raise ValueError('Небезопасные или дублирующиеся пути архива.')
        if name != 'manifest.json' and not name.startswith('data/'):
            z.close(); raise ValueError('Неожиданное содержимое архива.')
        names.add(name.lower()); total += info.file_size
        if total > LIMIT or len(names) > 20000:
            z.close(); raise ValueError('Превышен лимит распаковки.')
    if 'manifest.json' not in z.namelist():
        z.close(); raise ValueError('В архиве отсутствует манифест.')
    manifest = json.loads(z.read('manifest.json'))
    if manifest.get('format') != 1 or manifest.get('platform') != 'win32':
        raise ValueError('Несовместимая версия или ОС резервной копии.')
    validate(manifest['config'])
    hashes = manifest['hashes']
    if set(hashes) != {n for n in z.namelist() if n != 'manifest.json'}:
        raise ValueError('Манифест не совпадает с файлами.')
    for name, digest in hashes.items():
        if hashlib.sha256(z.read(name)).hexdigest() != digest:
            raise ValueError('Контрольная сумма не совпадает.')
    return z, manifest


def extract_verified(data, destination):
    z, manifest = inspect_zip(data)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    with z:
        for name in manifest['hashes']:
            p = destination / name.removeprefix('data/')
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, 'xb') as out:
                out.write(z.read(name))
    return manifest


def backup(store, life, pid, target):
    p = life.idle(pid, recovery=True)
    config = json.loads(p['config'])
    manifest = {'format': 1, 'platform': 'win32', 'browser': life.browser_identity(),
                'config': config, 'clean': bool(p['clean'])}
    if (config.get('proxy') or {}).get('auth') == 'managed':
        from .proxy_vault import load_proxy, encrypt_proxy, decode_proxy
        proxy = load_proxy(store, pid, config['proxy'])
        encrypted_proxy = encrypt_proxy(proxy)
        decode_proxy(encrypted_proxy, config['proxy'])
        manifest['proxy_secret'] = base64.b64encode(encrypted_proxy).decode('ascii')
    directory = store.path(pid)
    safe_tree(directory, private=True)
    files = [f for f in directory.rglob('*') if f.is_file()] if directory.exists() else []
    if sum(f.stat().st_size for f in files) > LIMIT - 1024 * 1024:
        raise ValueError('В 0.1 резервная копия ограничена 127 МиБ исходных данных.')
    output = io.BytesIO(); hashes = {}
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in files:
            data = f.read_bytes(); name = 'data/' + f.relative_to(directory).as_posix()
            hashes[name] = hashlib.sha256(data).hexdigest(); z.writestr(name, data)
        manifest['hashes'] = hashes
        z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False))
    data = output.getvalue()
    encrypted = MAGIC + protect(data)
    # Read every member back through DPAPI and verify its hash without writing
    # a second plaintext copy of cookies, tokens and storage into staging.
    checked, checked_manifest = inspect_zip(unprotect(encrypted[len(MAGIC):]))
    with checked:
        if checked_manifest != manifest:
            raise ValueError('Проверка содержимого резервной копии не прошла.')
    atomic_write(target, encrypted)
    store.event('backup_verified', pid)


def restore(store, life, source):
    source = Path(source)
    if source.stat().st_size > LIMIT + 1048576:
        raise ValueError('Файл превышает лимит.')
    data = source.read_bytes()
    if not data.startswith(MAGIC):
        raise ValueError('Ожидается защищённая резервная копия Exradrect.')
    plain = unprotect(data[len(MAGIC):])
    z, manifest = inspect_zip(plain); z.close()
    if manifest['browser'] != life.browser_identity():
        raise ValueError('Ядро изменилось. 0.1 требует точного совпадения SHA-256 исполняемого файла.')
    if shutil.disk_usage(store.root).free < LIMIT * 2:
        raise ValueError('Недостаточно свободного места для восстановления.')
    pid = str(uuid.uuid4())
    cfg = manifest['config']
    cfg['name'] = (cfg['name'] + ' (восстановлен)')[:120]
    cfg = validate(cfg)
    secret = None
    encrypted_proxy = None
    if 'proxy_secret' in manifest:
        from .proxy_vault import decode_proxy, encrypt_proxy, secret_path
        endpoint = cfg.get('proxy') or {}
        if endpoint.get('auth') != 'managed':
            raise ValueError('Пароль в копии не относится к настроенному прокси.')
        try:
            encrypted_proxy = base64.b64decode(manifest['proxy_secret'], validate=True)
        except (TypeError, ValueError) as error:
            raise ValueError('Повреждён пароль прокси в резервной копии.') from error
        encrypted_proxy = encrypt_proxy(decode_proxy(encrypted_proxy, endpoint), pid)
        secret = secret_path(store, pid)
    staging_root = store.root/'staging'
    if staging_root.resolve() != staging_root:
        raise ValueError('Небезопасный каталог восстановления.')
    with tempfile.TemporaryDirectory(dir=staging_root) as tmp:
        staging = Path(tmp)/'restored'
        extract_verified(plain, staging)
        destination = store.path(pid)
        staging.rename(destination)
        try:
            if secret is not None:
                secret.parent.mkdir(exist_ok=True)
                atomic_write(secret, encrypted_proxy)
            import time
            body = json.dumps(cfg, ensure_ascii=False); now = time.time()
            with store.db:
                store.db.execute('INSERT INTO profiles(id,config,created,modified,state,clean) VALUES(?,?,?,?,?,?)',
                                 (pid,body,now,now,'recovery',0))
                store.db.execute('INSERT INTO history VALUES(?,?,?,?)', (pid,1,body,now))
        except Exception:
            if secret is not None:
                secret.unlink(missing_ok=True)
            destination.rename(staging)
            raise
    store.event('backup_restored', pid)
    return pid

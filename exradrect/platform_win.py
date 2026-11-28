"""Windows boundary. No shell interpolation of profile data."""
import ctypes
import json
import os
import subprocess
from pathlib import Path


def filesystem_path(path):
    """Use Win32 extended-length syntax when ordinary file APIs can hit MAX_PATH."""
    path = Path(path)
    if os.name != 'nt' or path.drive.startswith(('\\\\?\\', '\\\\.\\')):
        return path
    absolute = os.path.abspath(path)
    # Directory creation also needs room for an 8.3 name within MAX_PATH.
    if len(absolute.encode('utf-16-le', errors='surrogatepass')) < 248 * 2:
        return path
    if absolute.startswith('\\\\'):
        return Path('\\\\?\\UNC\\' + absolute[2:])
    return Path('\\\\?\\' + absolute)


class InstanceLock:
    def __init__(self, path):
        import msvcrt
        self.file = open(path, 'a+b')
        self.file.seek(0)
        if not self.file.read(1):
            self.file.write(b'0'); self.file.flush()
        self.file.seek(0)
        try:
            msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.file.close()
            raise RuntimeError('Это хранилище уже открыто другим менеджером.')

    def close(self):
        self.file.close()


def inventory():
    command = ('[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new(); '
               'Get-CimInstance Win32_Process -ErrorAction Stop | '
               'Select-Object ProcessId,ParentProcessId,CreationDate,CommandLine | '
               'ConvertTo-Json -Compress')
    p = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', command],
                       capture_output=True, timeout=25, creationflags=0x08000000)
    if p.returncode:
        raise RuntimeError('Не удалось проверить процессы. Операция заблокирована.')
    rows = json.loads(p.stdout.decode('utf-8-sig', errors='replace'))
    return rows if isinstance(rows, list) else [rows]


def matching_processes(rows, directory, tracked=None):
    target = str(Path(directory).resolve()).lower()
    found = {r['ProcessId'] for r in rows
             if target in (r.get('CommandLine') or '').lower()}
    for old in tracked or []:
        for row in rows:
            if (row['ProcessId'] == old['ProcessId'] and
                    row['CreationDate'] == old['CreationDate']):
                found.add(row['ProcessId'])
    while True:
        children = {r['ProcessId'] for r in rows if r['ParentProcessId'] in found}
        if children <= found:
            break
        found |= children
    return [{'ProcessId': r['ProcessId'], 'CreationDate': r['CreationDate']}
            for r in rows if r['ProcessId'] in found]


def close_windows(pids):
    user = ctypes.WinDLL('user32', use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    user.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    @callback_type
    def callback(hwnd, unused):
        pid = ctypes.c_ulong()
        user.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        if pid.value in pids:
            user.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE, not TerminateProcess
        return True
    user.EnumWindows(callback, 0)


def protect(data):
    """DPAPI CurrentUser. Backups are bound to this Windows account/machine."""
    return _crypt(data, False)


def unprotect(data):
    return _crypt(data, True)


def _crypt(data, decrypt):
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source, result = Blob(len(data), buffer), Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise RuntimeError('DPAPI: шифрование/расшифровка не удалось для этой учётной записи.')
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel.LocalFree(result.data)


def discover_browser():
    candidates = [Path(__file__).resolve().parent.parent / 'browser/chrome.exe',
                  Path(__file__).resolve().parent.parent / 'chrome-win/chrome.exe',
                  Path(__file__).resolve().parent.parent.parent / 'chrome-win/chrome.exe',
                  Path(os.environ.get('LOCALAPPDATA', '.')) / 'Chromium/Application/chrome.exe',
                  Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')) / 'Chromium/Application/chrome.exe',
                  Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')) /
                  'Google/Chrome/Application/chrome.exe',
                  Path(os.environ.get('PROGRAMFILES(X86)', 'C:/Program Files (x86)')) /
                  'Microsoft/Edge/Application/msedge.exe']
    return next((str(p) for p in candidates if p.is_file()), '')


def file_version(path):
    from ctypes import wintypes
    dll=ctypes.WinDLL('version',use_last_error=True)
    dll.GetFileVersionInfoSizeW.argtypes=[wintypes.LPCWSTR,ctypes.c_void_p]
    dll.GetFileVersionInfoW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p]
    dll.VerQueryValueW.argtypes=[ctypes.c_void_p,wintypes.LPCWSTR,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(wintypes.UINT)]
    size=dll.GetFileVersionInfoSizeW(str(path),None)
    if not size:return 'unknown'
    buffer=ctypes.create_string_buffer(size)
    if not dll.GetFileVersionInfoW(str(path),0,size,buffer):return 'unknown'
    value=ctypes.c_void_p();length=wintypes.UINT()
    if not dll.VerQueryValueW(buffer,chr(92),ctypes.byref(value),ctypes.byref(length)):return 'unknown'
    data=ctypes.cast(value,ctypes.POINTER(wintypes.DWORD))
    return '.'.join(str(n) for n in (data[2]>>16,data[2]&65535,data[3]>>16,data[3]&65535))

"""Read Unicode text from the Windows clipboard without exposing its contents."""
import ctypes
from ctypes import wintypes


class ClipboardError(Exception):
    def __init__(self,code):
        self.code=code
        super().__init__(code)


def read_text():
    user=ctypes.WinDLL('user32',use_last_error=True)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    user.OpenClipboard.argtypes=[wintypes.HWND]; user.OpenClipboard.restype=wintypes.BOOL
    user.CloseClipboard.argtypes=[]; user.CloseClipboard.restype=wintypes.BOOL
    user.GetClipboardData.argtypes=[wintypes.UINT]; user.GetClipboardData.restype=wintypes.HANDLE
    user.IsClipboardFormatAvailable.argtypes=[wintypes.UINT]; user.IsClipboardFormatAvailable.restype=wintypes.BOOL
    kernel.GlobalLock.argtypes=[wintypes.HGLOBAL]; kernel.GlobalLock.restype=ctypes.c_void_p
    kernel.GlobalUnlock.argtypes=[wintypes.HGLOBAL]; kernel.GlobalUnlock.restype=wintypes.BOOL
    kernel.GlobalSize.argtypes=[wintypes.HGLOBAL]; kernel.GlobalSize.restype=ctypes.c_size_t
    if not user.OpenClipboard(None):
        raise ClipboardError('access_denied' if ctypes.get_last_error()==5 else 'busy')
    try:
        if not user.IsClipboardFormatAvailable(13): raise ClipboardError('empty')
        handle=user.GetClipboardData(13)
        if not handle: raise ClipboardError('unavailable')
        size=kernel.GlobalSize(handle)
        if size<2 or size>1024*1024: raise ClipboardError('invalid_data')
        pointer=kernel.GlobalLock(handle)
        if not pointer: raise ClipboardError('unavailable')
        try:
            data=ctypes.string_at(pointer,size)
            text=data[:len(data)//2*2].decode('utf-16-le',errors='replace').split('\0',1)[0]
        finally: kernel.GlobalUnlock(handle)
        return text
    finally: user.CloseClipboard()


def write_private_text(hwnd, value):
    """Publish text only after Windows accepts its history and cloud exclusion marker."""
    user = ctypes.WinDLL('user32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    user.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user.OpenClipboard.argtypes = [wintypes.HWND]
    user.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user.SetClipboardData.restype = wintypes.HANDLE
    user.GetClipboardSequenceNumber.restype = wintypes.DWORD
    kernel.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel.GlobalLock.restype = ctypes.c_void_p
    kernel.GlobalUnlock.argtypes = kernel.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel.GlobalFree.restype = wintypes.HGLOBAL

    def put(fmt, data):
        memory = kernel.GlobalAlloc(2, len(data))
        if not memory:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            ptr = kernel.GlobalLock(memory)
            if not ptr:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                ctypes.memmove(ptr, data, len(data))
            finally:
                kernel.GlobalUnlock(memory)
            if not user.SetClipboardData(fmt, memory):
                raise ctypes.WinError(ctypes.get_last_error())
            memory = None  # Windows owns the allocation.
        finally:
            if memory:
                kernel.GlobalFree(memory)

    marker = user.RegisterClipboardFormatW('ExcludeClipboardContentFromMonitorProcessing')
    if not marker or not user.OpenClipboard(hwnd):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not user.EmptyClipboard():
            raise ctypes.WinError(ctypes.get_last_error())
        import secrets
        ownership = secrets.token_bytes(16)
        put(marker, ownership)
        put(13, (value + chr(0)).encode('utf-16-le'))
        return ownership
    finally:
        user.CloseClipboard()


def clear_private_text(sequence):
    """Return False if locked. Leave a newer clipboard untouched."""
    if not sequence:
        return True
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.GetClipboardSequenceNumber.restype = wintypes.DWORD
    if not user.OpenClipboard(None):
        return False
    try:
        fmt = user.RegisterClipboardFormatW('ExcludeClipboardContentFromMonitorProcessing')
        user.GetClipboardData.argtypes = [wintypes.UINT]
        user.GetClipboardData.restype = wintypes.HANDLE
        handle = user.GetClipboardData(fmt)
        if not handle:
            return True
        kernel = ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.GlobalSize.argtypes = kernel.GlobalLock.argtypes = kernel.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        kernel.GlobalSize.restype = ctypes.c_size_t
        kernel.GlobalLock.restype = ctypes.c_void_p
        if kernel.GlobalSize(handle) < len(sequence):
            return True
        pointer = kernel.GlobalLock(handle)
        if not pointer:
            return False
        try:
            ours = ctypes.string_at(pointer,len(sequence)) == sequence
        finally:
            kernel.GlobalUnlock(handle)
        return not ours or bool(user.EmptyClipboard())
    finally:
        user.CloseClipboard()

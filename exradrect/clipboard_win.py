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

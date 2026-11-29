"""Per-user Windows integration. OS preferences are changed only by explicit UI actions."""

import ctypes
from ctypes import wintypes as wt
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import winreg

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def dark_mode():
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        ) as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def ui_language(choice):
    if choice != "system":
        return choice
    return "ru" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x19 else "en"


def manager_command(root, browser="", *, fallback=False):
    if getattr(sys, "frozen", False):
        cmd = [sys.executable]
    else:
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        cmd = [str(pythonw), str(Path(__file__).resolve().parents[1] / "tools" / "windows_entry.py")]
    cmd += ["--data", str(Path(root).resolve())]
    if browser:
        cmd += ["--fallback-browser" if fallback else "--browser", str(browser)]
    return cmd


def app_id(root):
    suffix = hashlib.sha256(os.path.normcase(str(Path(root).resolve())).encode()).hexdigest()[:12]
    return "Extrad." + suffix


def autostart(root):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return bool(winreg.QueryValueEx(key, app_id(root))[0])
    except FileNotFoundError:
        return False


def set_autostart(root, browser, enabled):
    command = subprocess.list2cmdline(manager_command(root, browser, fallback=True))
    if enabled and len(command) > 260:
        raise ValueError("Путь для автозапуска Windows длиннее 260 символов.")
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, app_id(root), 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, app_id(root))
            except FileNotFoundError:
                pass


def open_os_page(page):
    pages = {
        "defaultapps",
        "privacy-microphone",
        "privacy-webcam",
        "network-proxy",
        "notifications",
        "network-vpn",
    }
    if page not in pages:
        raise ValueError("Неизвестная страница параметров Windows.")
    os.startfile("ms-settings:" + page)


def default_link_schemes(root):
    identifier = app_id(root) + ".URL"
    active = []
    for scheme in ("http", "https"):
        key_path = rf"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\{scheme}\UserChoice"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                if winreg.QueryValueEx(key, "ProgId")[0].casefold() == identifier.casefold():
                    active.append(scheme.upper())
        except FileNotFoundError:
            pass
    return active


def register_links(root, browser):
    identifier = app_id(root)
    prog = identifier + ".URL"
    capabilities = "Software\\" + identifier + "\\Capabilities"

    def set_values(path, values):
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
            for name, value in values.items():
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    command = subprocess.list2cmdline(manager_command(root, browser, fallback=True)) + ' --open-url "%1"'
    set_values("Software\\Classes\\" + prog, {"": "Extrad HTTP", "URL Protocol": ""})
    set_values("Software\\Classes\\" + prog + "\\shell\\open\\command", {"": command})
    set_values(
        capabilities, {"ApplicationName": "Extrad", "ApplicationDescription": "Extrad browser profiles"}
    )
    set_values(capabilities + "\\URLAssociations", {"http": prog, "https": prog})
    set_values(r"Software\RegisteredApplications", {identifier: capabilities})
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    open_os_page("defaultapps")


def ram_workspace(path):
    path = Path(path).resolve(strict=True)
    if not path.is_dir() or ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(path.anchor)) != 6:
        raise ValueError("Выберите каталог на томе, который Windows определяет как RAM-диск.")
    return path / "Extrad"


class _Balloon(ctypes.Structure):
    _fields_ = [
        ("size", wt.DWORD),
        ("hwnd", wt.HWND),
        ("id", wt.UINT),
        ("flags", wt.UINT),
        ("callback", wt.UINT),
        ("icon", wt.HICON),
        ("tip", wt.WCHAR * 128),
        ("state", wt.DWORD),
        ("mask", wt.DWORD),
        ("info", wt.WCHAR * 256),
        ("timeout", wt.UINT),
        ("title", wt.WCHAR * 64),
        ("info_flags", wt.DWORD),
        ("guid", ctypes.c_ubyte * 16),
        ("balloon_icon", wt.HICON),
    ]


def desktop_notice(root, text):
    api = ctypes.windll.shell32.Shell_NotifyIconW
    data = _Balloon()
    data.size = ctypes.sizeof(data)
    data.hwnd = root.winfo_id()
    data.id = 1
    loader = ctypes.windll.user32.LoadIconW
    loader.restype = wt.HICON
    data.icon = loader(None, 32512)
    data.flags = 2 | 4
    data.tip = "Extrad"
    api(0, ctypes.byref(data))
    data.flags = 16
    data.title = "Extrad"
    data.info = str(text)[:250]
    data.info_flags = 1 | 16
    api(1, ctypes.byref(data))
    timer = getattr(root, "_balloon_timer", None)
    if timer:
        root.after_cancel(timer)
    root._balloon_timer = root.after(12000, lambda: api(2, ctypes.byref(data)))

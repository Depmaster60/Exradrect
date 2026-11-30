"""Desktop privacy boundaries, exercised only with disposable profile data."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from exradrect.notifications import Notice
from exradrect.platform_win import matching_processes


class DesktopPrivacy(unittest.TestCase):
    def test_foreign_paths_documents_and_other_browser_are_not_owned(self):
        with tempfile.TemporaryDirectory(prefix='profile boundaries ') as temp:
            profile = Path(temp) / 'first'
            other = Path(temp) / 'second'
            def row(pid, parent, *args):
                return dict(ProcessId=pid, ParentProcessId=parent, CreationDate='created',
                            CommandLine=subprocess.list2cmdline(args))
            rows = [row(1, 0, 'chrome.exe', '--user-data-dir='+str(profile)),
                    row(2, 1, 'chrome.exe', '--type=renderer'),
                    row(3, 0, 'editor.exe', str(profile/'Cookies')),
                    row(4, 0, 'chrome.exe', '--user-data-dir='+str(profile)+'-backup'),
                    row(5, 1, 'chrome.exe', '--user-data-dir='+str(other)),
                    row(6, 5, 'chrome.exe', '--type=renderer'),
                    row(7, 0, 'editor.exe', '--', '--user-data-dir='+str(profile))]
            owned=matching_processes(rows,profile,[{'ProcessId':5,'CreationDate':'created'}])
            self.assertEqual([item['ProcessId'] for item in owned],[1,2])

    def test_windows_notification_excludes_profile_and_status_details(self):
        notice=Mock()
        notice.runtime.options.desktop_notices=True
        notice.runtime.options.notices=False
        notice._root.return_value.state.return_value='iconic'
        notice._root.return_value.extrad_translate=str
        notice.message.get.return_value='Profile example · 192.0.2.44'
        with patch('exradrect.windows_settings.desktop_notice') as balloon,patch('exradrect.ui_sound.play'):
            Notice.show(notice)
        self.assertNotIn('192.0.2.',balloon.call_args.args[1])
        self.assertNotIn('example',balloon.call_args.args[1])

    @unittest.skipUnless(os.name=='nt','Windows clipboard')
    def test_private_clipboard_on_separate_window_station(self):
        process=subprocess.run([sys.executable,'-m','tests.test_desktop_privacy','--private-station'],
                               capture_output=True,timeout=12)
        if process.returncode==77:self.skipTest('OS denied a separate test window station')
        self.assertEqual(process.returncode,0,process.stderr.decode(errors='replace'))


def test_station():
    import ctypes as c
    from ctypes import wintypes as wt
    import uuid
    from exradrect.clipboard_win import write_private_text,clear_private_text,read_text
    user=c.WinDLL('user32',use_last_error=True)
    user.CreateWindowStationW.argtypes=[wt.LPCWSTR,wt.DWORD,wt.DWORD,c.c_void_p]
    user.CreateWindowStationW.restype=wt.HANDLE
    user.SetProcessWindowStation.argtypes=[wt.HANDLE]
    user.CreateDesktopW.argtypes=[wt.LPCWSTR,wt.LPCWSTR,c.c_void_p,wt.DWORD,wt.DWORD,c.c_void_p]
    user.CreateDesktopW.restype=wt.HANDLE
    user.SetThreadDesktop.argtypes=[wt.HANDLE]
    # Only CI on its disposable hosted Windows VM opts into the runner's clipboard.
    if os.environ.get('EXTRAD_TEST_DISPOSABLE_CLIPBOARD') != '1':
        station=user.CreateWindowStationW('ExtradQA'+uuid.uuid4().hex,0,0x000F037F,None)
        if not station or not user.SetProcessWindowStation(station):return 77
        desktop=user.CreateDesktopW('Test',None,None,0,0x000F01FF,None)
        if not desktop or not user.SetThreadDesktop(desktop):return 77
    import tkinter as tk
    root=tk.Tk();root.withdraw();root.update()
    try:
        first=write_private_text(root.winfo_id(),'disposable secret')
        assert read_text()=='disposable secret'
        fmt=user.RegisterClipboardFormatW('ExcludeClipboardContentFromMonitorProcessing')
        assert user.IsClipboardFormatAvailable(fmt)
        second=write_private_text(root.winfo_id(),'different test text')
        assert clear_private_text(first) and read_text()=='different test text'
        assert clear_private_text(second) and not user.IsClipboardFormatAvailable(13)
    finally:root.destroy()
    return 0


if __name__=='__main__' and '--private-station' in sys.argv:
    sys.exit(test_station())

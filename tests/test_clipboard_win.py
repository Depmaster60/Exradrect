import ctypes
import unittest
from unittest.mock import Mock,patch
from exradrect.clipboard_win import read_text,ClipboardError


class ClipboardTests(unittest.TestCase):
    def setup_api(self,text='Тест 🧩'):
        data=(text+'\0').encode('utf-16-le')
        self.buffer=ctypes.create_string_buffer(data)
        user=Mock(); kernel=Mock()
        user.OpenClipboard.return_value=True
        user.IsClipboardFormatAvailable.return_value=True
        user.GetClipboardData.return_value=123
        kernel.GlobalSize.return_value=len(data)
        kernel.GlobalLock.return_value=ctypes.addressof(self.buffer)
        return user,kernel

    def test_unicode_is_read_with_handles_closed(self):
        user,kernel=self.setup_api()
        with patch('exradrect.clipboard_win.ctypes.WinDLL',side_effect=[user,kernel]):
            self.assertEqual(read_text(),'Тест 🧩')
        user.CloseClipboard.assert_called_once()
        kernel.GlobalUnlock.assert_called_once_with(123)

    def test_denial_is_distinct_and_no_invalid_close(self):
        user,kernel=self.setup_api(); user.OpenClipboard.return_value=False
        with patch('exradrect.clipboard_win.ctypes.WinDLL',side_effect=[user,kernel]),patch('exradrect.clipboard_win.ctypes.get_last_error',return_value=5):
            with self.assertRaises(ClipboardError) as error: read_text()
        self.assertEqual(error.exception.code,'access_denied')
        user.CloseClipboard.assert_not_called()

    def test_empty_and_large_data_are_rejected(self):
        for empty in (True,False):
            user,kernel=self.setup_api()
            user.IsClipboardFormatAvailable.return_value=not empty
            kernel.GlobalSize.return_value=2*1024*1024
            with patch('exradrect.clipboard_win.ctypes.WinDLL',side_effect=[user,kernel]):
                with self.assertRaises(ClipboardError) as error: read_text()
            self.assertEqual(error.exception.code,'empty' if empty else 'invalid_data')
            user.CloseClipboard.assert_called_once()
            kernel.GlobalLock.assert_not_called()

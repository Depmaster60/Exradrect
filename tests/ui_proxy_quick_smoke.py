"""Exercise paste and mixed file results in the standalone Tk checker."""
from pathlib import Path
import tempfile
import time
import tkinter as tk
from unittest.mock import patch

from exradrect.proxy_check import parse_proxy
from exradrect.proxy_quick import QuickCheck


def wait_for_results(app):
    deadline = time.monotonic() + 5
    while app.remaining and time.monotonic() < deadline:
        app.root.update()
        time.sleep(0.02)
    assert not app.remaining, 'The quick checker did not finish'
    app.root.update()


def main():
    root = tk.Tk()
    try:
        app = QuickCheck(root)
        root.update()
        parsed = parse_proxy('socks5://fixture:TEST-SECRET@[2001:db8::2]:1080')
        latency = {'ok':True, 'external_ip':'2001:db8::3', 'elapsed_ms':55}
        with patch('exradrect.clipboard_win.read_text', return_value='[2001:db8::2]:1080:fixture:TEST-SECRET'), \
             patch('exradrect.proxy_quick.detect_proxy', return_value=parsed), \
             patch('exradrect.proxy_quick.check_proxy', return_value=latency):
            app.controls[0].invoke()
            wait_for_results(app)
        assert app.table.set('1','type') == 'SOCKS5'
        assert app.table.set('1','state') == 'Работает'
        assert app.table.set('1','checks') == '3/3'
        assert app.table.set('1','latency') == '55 мс'
        assert not app.raw.get() and 'TEST-SECRET' not in app.details.get('1.0','end')

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'proxies.txt'
            path.write_text('http://192.0.2.3:8080\nbad:super-secret\n', encoding='utf-8')
            failure = {'ok':False, 'error_code':'timeout'}
            with patch('tkinter.filedialog.askopenfilename', return_value=str(path)), \
                 patch('exradrect.proxy_quick.check_proxy', return_value=failure):
                app.controls[2].invoke()
                wait_for_results(app)
        assert app.table.set('1','state') == 'С ошибкой'
        assert 'Сервер не ответил вовремя' in app.details.get('1.0','end')
        assert app.table.set('2','state') == 'Формат'
        app.table.selection_set('2')
        root.update()
        assert 'порт' in app.details.get('1.0','end').lower()
        assert 'super-secret' not in app.details.get('1.0','end')
        print('PASS: quick checker paste, quality, mixed file, errors and credential redaction', flush=True)
    finally:
        root.destroy()


if __name__ == '__main__':
    main()

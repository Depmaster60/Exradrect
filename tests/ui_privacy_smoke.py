"""Actual widgets and persistence; no real core or external network is claimed."""
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import tkinter as tk
from unittest.mock import patch
from exradrect.dashboard import App
from exradrect.store import Store
from exradrect.lifecycle import Lifecycle
from exradrect.fingerprint_model import random_environment
from exradrect.checker_ui import request_checks


def descendants(parent):
    for child in parent.winfo_children():yield child;yield from descendants(child)


def button(parent,text):
    return next(w for w in descendants(parent) if w.winfo_class() in ('Button','TButton','Checkbutton') and w.cget('text')==text)


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    store=Store(temp);root=tk.Tk();errors=[]
    try:
        core=Path(temp)/'chrome.exe';core.write_bytes(b'not a browser')
        pid=store.create_many([{'name':'Privacy QA','environment':random_environment('159.0.8153.0'),
                                'proxy':{'scheme':'socks5','host':'proxy.invalid','port':1080,'auth':'none'}}])[0]
        app=App(root,store,Lifecycle(store,str(core),scanner=lambda:[]),'');root.report_callback_exception=lambda *args:errors.append(args)
        root.update();app.table.selection_set(pid);root.update()
        with patch('exradrect.platform_win.file_version',return_value='159.0.8153.0'):
            dialog=app.fingerprint_window();root.update()
            for key in ('canvas_toggle','audio_toggle','voices_toggle','media_toggle'):
                dialog.controls[key].invoke()
            dialog.controls['webrtc'].set('socks5_udp')
            dialog.controls['font_policy'].set(True)
            button(dialog,'Сохранить отпечаток').invoke();root.update()
            env=json.loads(store.get(pid)['config'])['environment'];seed=env['privacy_seed']
            assert env['audio_noise'] and env['font_policy']=='windows-core' and env['voice_language']=='ru' and env['media']=='synthetic'
            assert env['canvas_noise'] and env['webrtc']=='socks5_udp'
            dialog=app.fingerprint_window();root.update();button(dialog,'Сохранить отпечаток').invoke();root.update()
            assert json.loads(store.get(pid)['config'])['environment']['privacy_seed']==seed
            dialog=app.fingerprint_window();root.update();button(dialog,'◉ НОВЫЙ ОТПЕЧАТОК').invoke()
            button(dialog,'Сохранить отпечаток').invoke();root.update()
            assert json.loads(store.get(pid)['config'])['environment']['privacy_seed']!=seed
        with patch('exradrect.lifecycle.subprocess.Popen') as process:
            try:app.life.start(pid)
            except ValueError as error:assert 'проверку' in str(error)
            else:raise AssertionError('Unverified core was allowed')
            process.assert_not_called();assert store.get(pid)['state']=='stopped'
        requested=[]
        app.life.controllers[pid]=SimpleNamespace(process=SimpleNamespace(poll=lambda:None),open_url=lambda url:requested.append(url))
        report=request_checks(app,pid,['Pixelscan','CreepJS'])
        assert requested==['https://pixelscan.net/','https://abrahamjuliot.github.io/creepjs/']
        assert all(row['verdict']=='not_measured' for row in report['checks'])
        dialog=app.checker_window();root.update();button(dialog,'Закрыть').invoke();root.update()
        assert not errors,errors
    finally:root.destroy();store.close()
print('PASS: privacy widgets, stable/replaced seed, persistence, launch blocked before Popen, checker URL dispatch only; native APIs/sites NOT verified')

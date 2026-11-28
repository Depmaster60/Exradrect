"""Real summary/generation and authenticated assignment widgets, temporary data."""
import json
from pathlib import Path
import tempfile
import tkinter as tk
from unittest.mock import patch
from exradrect.dashboard import App
from exradrect.store import Store
from exradrect.lifecycle import Lifecycle
from exradrect.fingerprint_model import random_environment
from exradrect.proxy_vault import load_proxy


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


def button(parent,text):
    return next(w for w in descendants(parent) if w.winfo_class() in ('TButton','Button') and w.cget('text')==text)


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    store=Store(temp);root=tk.Tk();errors=[]
    try:
        core=Path(temp)/'chrome.exe';core.write_bytes(b'fixture-not-a-browser')
        env=random_environment('159.0.8153.0');pid=store.create_many([{'name':'Сводка QA','environment':env}])[0]
        app=App(root,store,Lifecycle(store,str(core),scanner=lambda:[]),'')
        root.report_callback_exception=lambda *args:errors.append('callback')
        root.update();app.table.selection_set(pid);root.update()
        with patch('exradrect.platform_win.file_version',return_value='159.0.8153.0'):
            dialog=app.fingerprint_window();root.update()
            texts=[w.cget('text') for w in descendants(dialog) if w.winfo_class()=='Label']
            assert 'Память' in texts and 'WebGL инфо' in texts
            button(dialog,'◉ НОВЫЙ ОТПЕЧАТОК').invoke();root.update()
            button(dialog,'Сохранить отпечаток').invoke();root.update()
            new=json.loads(store.get(pid)['config'])['environment']
            assert new['identity']['seed']!=env['identity']['seed']
            with patch('exradrect.native_persona.capabilities',return_value={'cpu_native','identity_native','webgl_info','webgpu_info'}):
                quick=app.quick_create();root.update()
            assert json.loads(store.get(quick)['config'])['environment']['identity']['browser_major']==159
            from exradrect.fingerprint_model import PROFILE_HARDWARE
            selected = json.loads(store.get(quick)['config'])['environment']
            assert (selected['gpu'],selected['cpu'],selected['device_memory']) in PROFILE_HARDWARE
        app.table.selection_set(pid);root.update()
        dialog=app.assign_proxy(pid);root.update()
        entries=[w for w in descendants(dialog) if w.winfo_class()=='TEntry']
        for entry,value in zip(entries,['socks5://127.0.0.1:1081','test-account','UI-TEST-PASSWORD']):
            entry.delete(0,'end');entry.insert(0,value)
        button(dialog,'Сохранить').invoke();root.update()
        cfg=json.loads(store.get(pid)['config'])
        assert cfg['proxy']['auth']=='managed'
        assert load_proxy(store,pid,cfg['proxy']).password=='UI-TEST-PASSWORD'
        dialog=app.assign_proxy(pid);root.update()
        entries=[w for w in descendants(dialog) if w.winfo_class()=='TEntry']
        assert entries[1].get()=='' and entries[2].get()==''
        button(dialog,'Сохранить').invoke();root.update()
        assert load_proxy(store,pid,json.loads(store.get(pid)['config'])['proxy']).password=='UI-TEST-PASSWORD'
        app.editor(pid);root.update()
        dialog=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
        button(dialog,'Сохранить').invoke();root.update()
        assert json.loads(store.get(pid)['config'])['proxy']['auth']=='managed'
        assert not errors,errors
    finally:root.destroy();store.close()
print('PASS: summary fields, stable random generation, random quick profile, DPAPI assignment/reuse, basic editor preserves auth; no real browser claim')

"""Real Tk draft/persistence checks with an explicit mocked GeoIP service."""
import json
from pathlib import Path
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.store import Store
from exradrect.proxy_geo import parse_geo


def descendants(parent):
    for child in parent.winfo_children():yield child;yield from descendants(child)


def button(parent,text):
    return next(w for w in descendants(parent) if w.winfo_class() in ('Button','TButton','Checkbutton') and w.cget('text')==text)


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    store=Store(temp);root=tk.Tk();errors=[]
    try:
        core=Path(temp)/'chrome.exe';core.write_bytes(b'not a browser')
        pid=store.create_many([{'name':'GeoIP QA','environment':{'timezone':'Europe/London'},
                               'proxy':{'scheme':'socks5','host':'proxy.invalid','port':1081,'auth':'none'}}])[0]
        app=App(root,store,Lifecycle(store,str(core),scanner=lambda:[]),'')
        root.report_callback_exception=lambda *args:errors.append(args)
        root.update();app.table.selection_set(pid);root.update()
        result=parse_geo({'success':True,'ip':'8.8.8.8','country_code':'US','timezone':{'id':'America/Los_Angeles'},'latitude':37.4,'longitude':-122.1})
        before=store.get(pid)['config']
        with patch('exradrect.platform_win.file_version',return_value='159.0.8153.0'),patch('exradrect.proxy_geo.resolve_proxy_geo',return_value=result) as resolve:
            dialog=app.fingerprint_window();root.update()
            dialog.controls['languages_mode'].set('proxy')
            dialog.controls['geolocation_mode'].set('proxy')
            assert store.get(pid)['config']==before
            dialog.controls['save']();root.update()
            cfg=json.loads(store.get(pid)['config']);env=cfg['environment']
            assert env['timezone']=='Europe/London'
            assert env['languages_mode']=='proxy' and env['geolocation_mode']=='proxy'
            from exradrect.proxy_geo import effective_environment
            effective=effective_environment(cfg,result)
            assert effective['languages']==['en-US','en']
            assert effective['geolocation']==result['geolocation']
            resolve.assert_not_called()
        assert not errors,errors
    finally:root.destroy();store.close()
print('PASS: IP language/geolocation modes, manual timezone preserved, explicit save and effective configuration; network NOT verified')

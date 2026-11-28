"""Real Tk prelaunch lookup without a proxy; no post-launch browser audit."""
import json
from pathlib import Path
import tempfile
import threading
import time
import tkinter as tk
from unittest.mock import patch
from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.proxy_geo import parse_geo
from exradrect.store import Store


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
    root=tk.Tk();store=Store(temporary);errors=[]
    try:
        core=Path(temporary)/'chrome.exe';core.write_bytes(b'fixture')
        pid=store.create_many([{'environment':{'timezone_mode':'proxy','languages_mode':'proxy','geolocation_mode':'proxy'}}])[0]
        app=App(root,store,Lifecycle(store,str(core),scanner=lambda:[]),'')
        root.report_callback_exception=lambda *args:errors.append(args)
        root.update();owner=threading.get_ident();release=threading.Event()
        original=store.get(pid)['config']
        result=parse_geo({'success':True,'ip':'8.8.8.8','country_code':'EE','timezone':{'id':'Europe/Tallinn'},'latitude':59.4,'longitude':24.7})
        def resolve(proxy):
            assert proxy is None and threading.get_ident()!=owner
            assert release.wait(3)
            return result
        def start(*args,**kwargs):
            assert threading.get_ident()==owner
            assert kwargs['geo_result']['environment']['timezone']=='Europe/Tallinn'
            assert kwargs['expected_config']==original
        with patch('exradrect.proxy_geo.resolve_connection_geo',side_effect=resolve) as lookup,patch.object(app.life,'start',side_effect=start) as launch,patch.object(app,'check_fingerprint') as audit:
            app.launch_profile(pid);root.update();launch.assert_not_called()
            ticks=[];root.after(0,lambda:ticks.append(True));root.update();assert ticks
            release.set();deadline=time.monotonic()+3
            while not launch.called:
                root.update();time.sleep(.01);assert time.monotonic()<deadline
            root.update();lookup.assert_called_once_with(None);audit.assert_not_called()
            assert '8.8.8.8' in app.message.get() and 'Europe/Tallinn' in app.message.get()
            assert store.get(pid)['config']==original
        assert not errors,errors
    finally:root.destroy();store.close()
print('PASS: system-route IP lookup off UI thread, one prelaunch result, no automatic browser audit, IP shown and configuration preserved; VPN/network are fixtures')

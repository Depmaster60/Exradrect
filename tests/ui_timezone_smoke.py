"""Real editor + asynchronous Auto timezone preflight with a controlled resolver."""
import json
from pathlib import Path
import tempfile
import threading
import time
import tkinter as tk
from unittest.mock import Mock,patch
from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.store import Store


def descendants(parent):
    for child in parent.winfo_children():yield child;yield from descendants(child)


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    store=Store(temp);root=tk.Tk();errors=[]
    try:
        core=Path(temp)/'chrome.exe';core.write_bytes(b'fixture')
        pid=store.create_many([{'name':'Auto timezone QA','proxy':{'scheme':'socks5','host':'proxy.invalid','port':1081,'auth':'none'},
                               'environment':{'cpu':4,'gpu':'microsoft_basic','device_memory':8}}])[0]
        life=Lifecycle(store,str(core),scanner=lambda:[]);app=App(root,store,life,'')
        root.report_callback_exception=lambda *args:errors.append(args)
        root.update();app.table.selection_set(pid);root.update()
        with patch('exradrect.platform_win.file_version',return_value='159.0.8153.0'):
            dialog=app.fingerprint_window();root.update()
            dialog.controls['gpu_mode'].set(False)
            dialog.controls['save']();root.update()
        cfg=json.loads(store.get(pid)['config'])
        assert cfg['environment']['timezone_mode']=='proxy' and 'gpu' not in cfg['environment']
        main=threading.get_ident();release=threading.Event()
        def resolve(proxy,timeout=10):
            assert threading.get_ident()!=main
            release.wait(2)
            return {'external_ip':'8.8.8.8','environment':{'timezone':'Europe/Tallinn'}}
        def start(*args,**kwargs):assert threading.get_ident()==main and kwargs['geo_result']['environment']['timezone']=='Europe/Tallinn'
        with patch('exradrect.proxy_geo.resolve_proxy_geo',side_effect=resolve),patch.object(life,'start',side_effect=start) as launch:
            app.launch_profile(pid);root.update();launch.assert_not_called()
            release.set();deadline=time.monotonic()+3
            while not launch.called:
                root.update();time.sleep(.01);assert time.monotonic()<deadline
            assert launch.call_args.kwargs['expected_config']==store.get(pid)['config']
        release.clear()
        with patch('exradrect.proxy_geo.resolve_proxy_geo',side_effect=resolve),patch.object(life,'start') as launch,patch.object(life,'stop') as stop:
            app.launch_profile(pid);app.stop();release.set()
            deadline=time.monotonic()+.3
            while time.monotonic()<deadline:root.update();time.sleep(.01)
            launch.assert_not_called();stop.assert_not_called()
        assert not errors,errors
    finally:root.destroy();store.close()
print('PASS: Auto timezone editor mode, real GPU selection, off-thread GeoIP, main-thread launch, cancellation and config snapshot; external proxy NOT verified')

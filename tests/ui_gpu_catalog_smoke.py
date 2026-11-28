"""Real Tk vendor/renderer dependencies and persistence; no GPU driver claim."""
import json
from pathlib import Path
import tempfile
import tkinter as tk
from unittest.mock import patch
from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.native_persona import GPU_PRESETS
from exradrect.store import Store


def descendants(parent):
    for child in parent.winfo_children():yield child;yield from descendants(child)


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
    store=Store(temporary);root=tk.Tk();errors=[]
    try:
        pid=store.create_many([{'name':'GPU catalog QA'}])[0]
        app=App(root,store,Lifecycle(store,'',scanner=lambda:[]),'')
        root.report_callback_exception=lambda *args:errors.append(args)
        root.update();app.table.selection_set(pid)
        with patch('exradrect.platform_win.file_version',return_value='159.0.8153.0'):
            dialog=app.fingerprint_window();root.update();controls=dialog.controls
            assert not controls['enabled'].get(),'Opening settings must not enable them'
            controls['gpu_mode'].set(True);controls['cpu_mode'].set(True);controls['memory_mode'].set(True)
            for key,item in GPU_PRESETS.items():
                controls['vendor'].set(item['vendor']);controls['renderer'].set(item['renderer']);root.update()
                assert controls['gpu'].get()==key
                choices=controls['renderer_combo'].cget('values')
                allowed=[p['renderer'] for p in GPU_PRESETS.values() if p['vendor']==item['vendor']]
                assert list(choices)==allowed
                assert int(controls['cpu'].get()) in item['cpu']
                assert int(controls['memory'].get()) in item['memory']
                values=[w.cget('text') for w in descendants(dialog) if w.winfo_class()=='Label']
                assert any(item['renderer'] in text for text in values),'Summary is stale after renderer change'
            controls['save']();root.update()
            assert json.loads(store.get(pid)['config'])['environment']['gpu']==key
            dialog=app.fingerprint_window();root.update()
            assert dialog.controls['gpu'].get()==key
            dialog.destroy()
        assert not errors,errors
    finally:root.destroy();store.close()
print('PASS: all catalog selections, vendor filter, CPU/RAM constraints, live summary and save/reopen; driver rendering NOT verified')

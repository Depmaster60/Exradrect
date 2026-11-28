"""Exercise manager navigation and the real extension page in a disposable profile."""
import json
import tempfile
import time
import tkinter as tk
from pathlib import Path

from exradrect.appearance import Appearance
from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.store import Store
from tools.verify_contexts import stop_controller


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
    store=Store(temp)
    Appearance(language='en').save(store.root/'appearance.json')
    browser=Path(__file__).resolve().parents[2]/'ExradrectBuild/chromium/src/out/Exradrect/chrome.exe'
    life=Lifecycle(store,str(browser),scanner=lambda:[])
    root=tk.Tk()
    try:
        app=App(root,store,life,'')
        pid,=store.create_many([{'name':'Настройки','folder':'Работа','environment':{'timezone':'Etc/UTC'}}])
        original=store.get(pid)['config']
        app.nav['groups'].invoke();root.update()
        assert app.title.get()=='Groups' and app.directory.table.set('Работа','value')=='1'
        app.directory.table.selection_set('Работа');app.directory.open()
        assert app.table.get_children()==(pid,) and app.table.set(pid,'name')=='Настройки'
        app.profile_columns.values['notes'].set(False);app.profile_columns.save()
        assert 'notes' not in app.table['displaycolumns'] and 'notes' in json.loads(app.profile_columns.path.read_text())
        app.nav['extensions'].invoke();root.update()
        assert app.title.get()=='Extensions' and app.directory.table.set(pid,'value')=='Stopped'
        app.directory.table.selection_set(pid);app.directory.open()
        controller=life.controllers[pid]
        deadline=time.monotonic()+12
        while time.monotonic()<deadline:
            targets=controller.protocol.call('Target.getTargets')['targetInfos']
            match=next((t for t in targets if t['url']=='chrome://extensions/'),None)
            if match:
                session=controller.sessions[match['targetId']]
                result=controller.protocol.call('Runtime.evaluate',{'expression':"!!document.querySelector('extensions-manager')",'returnByValue':True},session)
                if result['result'].get('value'):break
            time.sleep(.1)
        else:raise AssertionError('Chromium extension manager did not render')
        assert original==store.get(pid)['config']
        print('PASS: English UI, group navigation, user data, saved columns and native Chromium extensions page',flush=True)
    finally:
        for controller in life.controllers.values():stop_controller(controller,[])
        root.destroy();store.close()

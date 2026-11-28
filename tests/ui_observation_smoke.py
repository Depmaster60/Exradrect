"""A blocked browser probe must not freeze Tk or write results after profile exit."""
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import threading
import time
import tkinter as tk
from unittest.mock import patch
from exradrect.dashboard import App
from exradrect.store import Store
from exradrect.lifecycle import Lifecycle
from exradrect.observations import latest


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    store=Store(temp);root=tk.Tk();callback_errors=[];messages=[];owner=threading.get_ident()
    try:
        pid=store.create_many([{'name':'Async QA','environment':{'cpu':4}}])[0]
        app=App(root,store,Lifecycle(store,'',scanner=lambda:[]),'');root.report_callback_exception=lambda *args:callback_errors.append(args)
        root.update();app.table.selection_set(pid);root.update()
        def pump(predicate):
            deadline=time.monotonic()+4
            while not predicate():
                root.update()
                if time.monotonic()>deadline:raise AssertionError('Tk callback timeout')
                time.sleep(.005)
            root.update()
        def controller_fixture():
            entered=threading.Event();release=threading.Event();threads=[]
            url='file:///diagnostic.html#fixture'
            def call(method,params,session,**kwargs):
                threads.append(threading.get_ident());assert session=='fresh_session'
                if 'document.readyState' in params['expression']:
                    entered.set()
                    if not release.wait(3):raise RuntimeError('fixture release timeout')
                    value={'ready':True,'url':url}
                else:value={'cpu':4,'memory':8,'ua':'fixture'}
                return {'result':{'value':json.dumps(value)}}
            controller=SimpleNamespace(error=None,process=SimpleNamespace(poll=lambda:None),protocol=SimpleNamespace(call=call),
                check_url=lambda:url,open_page=lambda _: {'sessionId':'fresh_session','targetId':'fresh'},sessions={'stale':'old_session'})
            return controller,entered,release,threads
        with patch('exradrect.ui.messagebox.showerror',side_effect=lambda *args,**kwargs:messages.append(args)):
            controller,entered,release,threads=controller_fixture();app.life.controllers[pid]=controller
            app.check_fingerprint();pump(entered.is_set)
            ticks=[];root.after(0,lambda:ticks.append(True));root.update()
            assert ticks and not release.is_set(),'UI must remain responsive while browser call waits'
            try:app.check_fingerprint()
            except ValueError as error:assert 'уже выполняется' in str(error)
            else:raise AssertionError('Duplicate diagnostic allowed')
            release.set();pump(lambda:pid not in app._environment_checks)
            cfg=json.loads(store.get(pid)['config']);report=latest(store,pid,cfg)
            assert report['observed']['cpu']==4 and report['source']=='fresh local diagnostic page'
            assert threads and all(thread!=owner for thread in threads)
            saved=(store.root/'observations'/(pid+'.json')).read_bytes()
            app.table.selection_set(pid);controller,entered,release,threads=controller_fixture();app.life.controllers[pid]=controller
            app.check_fingerprint();pump(entered.is_set);app.life.controllers.pop(pid);release.set()
            pump(lambda:pid not in app._environment_checks)
            assert messages and 'завершился' in messages[-1][1]
            assert (store.root/'observations'/(pid+'.json')).read_bytes()==saved
            assert 'не сохранены' in app.message.get()
        assert not callback_errors,callback_errors
    finally:root.destroy();store.close()
print('PASS: actual Tk stays responsive, duplicate guard, fresh session, owner-thread persistence, no write after profile exit; browser boundary is a fixture')

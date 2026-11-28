"""Real profile environment editor; no browser or real user store involved."""
import json
from pathlib import Path
import tempfile
import tkinter as tk
from unittest.mock import patch
from exradrect.dashboard import App
from exradrect.store import Store
from exradrect.lifecycle import Lifecycle


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def button(parent,text):
    return next(w for w in descendants(parent) if w.winfo_class()=='TButton' and w.cget('text')==text)


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    store=Store(temp); root=tk.Tk(); errors=[]
    try:
        pid=store.create_many([{'name':'Отпечаток QA'}])[0]
        app=App(root,store,Lifecycle(store,'',scanner=lambda:[]),'')
        root.report_callback_exception=lambda *args:errors.append('callback')
        root.update(); app.table.selection_set(pid); root.update()
        assert str(app.fingerprint_button.cget('state'))=='normal'
        app.fingerprint_button.invoke(); root.update()
        dialog=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
        controls=dialog.controls
        for key,value in {'enabled':True,'timezone_mode':'manual','timezone':'Europe/London',
                          'cpu_mode':True,'cpu':'8','languages_mode':'manual','languages':'en-GB,en'}.items():
            controls[key].set(value)
        button(dialog,'Сохранить отпечаток').invoke(); root.update()
        env=json.loads(store.get(pid)['config'])['environment']
        assert env['timezone']=='Europe/London' and env['cpu']==8 and env['languages']==['en-GB','en']
        # Saving the old basic editor must not overwrite the newer environment.
        app.editor(pid); root.update()
        basic=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
        dialog=app.fingerprint_window(); root.update()
        dialog.controls['cpu'].set('4')
        button(dialog,'Сохранить отпечаток').invoke(); root.update()
        button(basic,'Сохранить').invoke(); root.update()
        assert json.loads(store.get(pid)['config'])['environment']['cpu']==4
        dialog=app.fingerprint_window(); root.update()
        button(dialog,'Штатная среда').invoke(); button(dialog,'Сохранить отпечаток').invoke(); root.update()
        assert json.loads(store.get(pid)['config'])['environment']=={}
        root.geometry('1100x680'); root.update()
        assert app.table.winfo_height()>200
        for widget in descendants(root):
            if widget.winfo_class()=='TButton' and widget.winfo_ismapped():
                assert widget.winfo_rootx()+widget.winfo_width()<=root.winfo_rootx()+root.winfo_width(),widget.cget('text')
        assert not errors,errors
    finally:
        root.destroy(); store.close()
print('PASS: real environment editor, preset, persistence, concurrent basic editor, native reset, minimum layout; browser emulation NOT verified')

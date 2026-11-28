"""Exercise the light workspace using disposable data and real Tk widgets."""
import json
import tempfile
import tkinter as tk
from pathlib import Path
from unittest.mock import patch
from exradrect.store import Store
from exradrect.lifecycle import Lifecycle
from exradrect.dashboard import App


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    store=Store(temp)
    ids=store.create_many([{'name':'Первый','folder':'Работа'}, {'name':'Второй'}])
    root=tk.Tk()
    try:
        app=App(root,store,Lifecycle(store,'',scanner=lambda:[]),'')
        root.update()
        assert root.cget('bg')==app.colors.surface and root.title().startswith('Extrad')
        app.toggle_all(); root.update()
        assert len(app.table.selection())==2
        assert all(app.table.set(pid,'check')=='☑' for pid in ids)
        app.toggle_all(); root.update()
        assert not app.table.selection()
        app.table.selection_set(ids[0]); app.table.focus(ids[0])
        app.refresh(); root.update()
        assert app.table.selection()==(ids[0],) and app.table.focus()==ids[0]
        app.query.set('совпадений нет'); root.update()
        assert app.empty_panel.winfo_ismapped() and app.empty_title.cget('text')=='Нет совпадений'
        app.empty_action.invoke(); root.update()
        assert not app.empty_panel.winfo_ismapped() and len(app.table.get_children())==2
        app.folder.set('Работа')
        pid=app.quick_create(); root.update()
        cfg=json.loads(store.get(pid)['config'])
        assert cfg['folder']=='Работа'
        env=cfg['environment']
        assert all(env[key]=='proxy' for key in ('timezone_mode','geolocation_mode','languages_mode'))
        assert env['geolocation_permission']=='ask' and env['ui_language_mode']=='language'
        assert env['screen']=={'width':1920,'height':1080,'scale':1} and 'gpu' in env
        assert not store.path(pid).exists()
        folder_dialog=app.create_folder()
        next(w for w in descendants(folder_dialog) if w.winfo_class()=='TEntry').insert(0,'Проект')
        next(w for w in descendants(folder_dialog) if w.winfo_class()=='TButton').invoke()
        root.update()
        assert json.loads(store.get(pid)['config'])['folder']=='Проект'
        # An empty folder has its own landing page. Renaming and deleting it keep the
        # independently selected profile and its settings in their original folder.
        app.table.selection_remove(*app.table.selection());root.update()
        empty_dialog=app.create_folder()
        next(w for w in descendants(empty_dialog) if w.winfo_class()=='TEntry').insert(0,'Черновики')
        next(w for w in descendants(empty_dialog) if w.winfo_class()=='TButton').invoke();root.update()
        assert app.title.get()=='Черновики' and app.empty_title.cget('text')=='Папка пуста'
        edit_dialog=app.edit_folder()
        entry=next(w for w in descendants(edit_dialog) if w.winfo_class()=='TEntry')
        entry.delete(0,'end');entry.insert(0,'Архив')
        next(w for w in descendants(edit_dialog) if w.winfo_class()=='TRadiobutton' and w.cget('text')=='★').invoke()
        next(w for w in descendants(edit_dialog) if w.winfo_class()=='TButton').invoke();root.update()
        assert app.folder_marks['Архив'][0]=='★' and 'Черновики' not in app._folder_names
        with patch('tkinter.messagebox.askyesno',return_value=False):
            app.delete_folder()
        assert app.folder.get()=='Архив'
        with patch('tkinter.messagebox.askyesno',return_value=True):
            app.delete_folder()
        root.update()
        assert 'Архив' not in app._folder_names and len(store.list())==3
        app.folder.set('Проект');app.table.selection_set(pid);root.update()
        app.show_proxies(); root.update()
        assert app.title.get()=='Прокси'
        assert app.proxy_table.winfo_ismapped() and not app.table.winfo_ismapped()
        dialog=app.assign_proxy(); root.update()
        entries=[w for w in descendants(dialog) if w.winfo_class()=='TEntry']
        entries[0].delete(0,'end'); entries[0].insert(0,'socks5://192.0.2.5:1080')
        save=next(w for w in descendants(dialog) if w.winfo_class()=='TButton' and w.cget('text')=='Сохранить')
        save.invoke(); root.update()
        assert len(app.proxy_table.get_children())==1
        row=app.proxy_table.get_children()[0]
        assert app.proxy_table.set(row,'status')=='Не проверен'
        assert app.proxy_table.set(row,'address')=='socks5://192.0.2.5:1080'
        app.proxy_library_view.query.set('no-match'); root.update()
        assert not app.proxy_table.get_children()
        assert app.counter.get()=='Показано 0 из 1'
        app.proxy_library_view.query.set(''); app.mode(False); app.folder.set('Все папки'); root.update()
        assert app.table.winfo_ismapped() and len(app.table.get_children())==3
        # Actual checkbox hit-test and click, including deselection.
        first=app.table.get_children()[0]
        app.table.selection_remove(*app.table.selection()); root.update()
        x,y,width,height=app.table.bbox(first,'check')
        for expected in (True,False):
            app.table.event_generate('<Button-1>',x=x+width//2,y=y+height//2)
            app.table.event_generate('<ButtonRelease-1>',x=x+width//2,y=y+height//2)
            root.update()
            assert (first in app.table.selection())==expected
        app.mode(True); root.update()
        assert app.title.get()=='Корзина'
        assert app.empty_title.cget('text')=='Корзина пуста' and not app.more_button.winfo_ismapped()
        app.empty_action.invoke(); root.update()
        assert not app.trash_mode and not app.actions.winfo_ismapped()
        app.mode(False); app.reset_filters(); root.update()
        app.table.selection_set(ids); root.update()
        assert app.actions.winfo_ismapped() and app.more_button.winfo_ismapped()
        assert app.delete_button.cget('text')=='Удалить'
        with patch('exradrect.workspace_ui.messagebox.askyesno',return_value=False):
            app.delete_button.invoke(); root.update()
        assert len(store.list())==3
        with patch('exradrect.workspace_ui.messagebox.askyesno',return_value=True):
            app.delete_button.invoke(); root.update()
        assert len(store.list())==1 and len(store.list(True))==2
        assert app.undo_button.winfo_ismapped()
        app.undo_button.invoke(); root.update()
        assert len(store.list())==3 and not store.list(True)
        assert not app.undo_button.winfo_ismapped()
        app.table.selection_set(ids[0]); root.update()
        with patch('exradrect.workspace_ui.messagebox.askyesno',return_value=True):
            app.delete_button.invoke(); root.update()
        app.mode(True); root.update()
        app.table.selection_set(ids[0]); root.update()
        assert app.delete_button.cget('text')=='Восстановить'
        assert str(app.launch_button.cget('state'))=='disabled'
        app._delete_key()
        assert len(store.list(True))==1
        app.delete_button.invoke(); root.update()
        assert not store.list(True)
        app.query.set('не найдено'); app.folder_query.set('скрыто')
        app.reset_filters(); root.update()
        assert app.query.get()=='' and app.folder_query.get()==''
        app.mode(False); root.geometry('1100x680'); root.update()
        for _ in range(4): app.poll()
        root.update_idletasks()
        scheduled={timer for timer in root.tk.call('after','info')
                   if str(root.tk.call('after','info',timer)[0]).endswith('poll')}
        assert scheduled=={app._poll_after}, 'Manual refresh created duplicate polling timers'
        assert app.table.winfo_height()>200
        for widget in descendants(root):
            if widget.winfo_class()=='TButton' and widget.winfo_ismapped():
                assert widget.winfo_rooty()+widget.winfo_height()<=root.winfo_rooty()+root.winfo_height()
                assert widget.winfo_rootx()+widget.winfo_width()<=root.winfo_rootx()+root.winfo_width()
        app.create_button.invoke(); root.update()
        editor=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
        entries=[w for w in descendants(editor) if w.winfo_class()=='TEntry']
        entries[0].delete(0,'end'); entries[0].insert(0,'Штатный тестовый профиль')
        entries[-1].insert(0,'http://127.0.0.1:8080')
        checkbox=next(w for w in descendants(editor) if w.winfo_class()=='TCheckbutton'
                      and w.cget('text')=='Штатная среда Chromium')
        checkbox.invoke()
        next(w for w in descendants(editor) if w.winfo_class()=='TButton'
             and w.cget('text')=='Сохранить').invoke()
        root.update()
        configs=[json.loads(row['config']) for row in store.list()]
        native=next(cfg for cfg in configs if cfg['name']=='Штатный тестовый профиль')
        assert native['environment']=={} and native['proxy']['port']==8080
        assert json.loads(store.get(pid)['config'])['environment']==env
        native_id=next(row['id'] for row in store.list()
                       if json.loads(row['config'])['name']=='Штатный тестовый профиль')
        store.path(native_id).mkdir()
        (store.path(native_id)/'Cookies').write_bytes(b'test fixture')
        app.service.trash(native_id)
        app.mode(True); root.update()
        app.table.selection_set(native_id); root.update()
        assert app.purge_button.winfo_ismapped()
        with patch('exradrect.workspace_ui.messagebox.askyesno',return_value=False):
            app.purge_button.invoke(); root.update()
        assert store.path(native_id).exists()
        with patch('exradrect.workspace_ui.messagebox.askyesno',return_value=True):
            app.purge_button.invoke(); root.update()
        assert store.list(True)==[] and not store.path(native_id).exists()
    finally:
        root.destroy(); store.close()
print('PASS: light workspace, quick profile, folders, checkboxes, proxy assignment, page switching, minimum layout; no network/browser launched')

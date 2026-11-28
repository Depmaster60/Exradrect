"""Exercise tab overflow, recycled row controls and page actions in real Tk."""
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from exradrect.appearance import Appearance
from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.store import Store


def run(folder):
    store = Store(folder)
    Appearance(theme='light',language='en').save(store.root/'appearance.json')
    names = [f'Group {idx:02} workspace' for idx in range(18)]
    ids = store.create_many([{'name':f'Browser {idx:02}','folder':names[idx%len(names)],
                              'tags':['QA']} for idx in range(48)])
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda _,value,trace:errors.append(value)
    try:
        life = Lifecycle(store,'',scanner=lambda:[])
        app = App(root,store,life,'')
        root.geometry('900x560')
        root.update()
        assert app.group_tabs.signature[2], 'Group overflow did not appear in the narrow window'
        app.folder.set(names[-1])
        root.update()
        assert app.group_tabs.current==names[-1]
        assert any(tab[0]==names[-1] for tab in app.group_tabs.signature[0])
        assert set(app.table.get_children())=={ids[17],ids[35]}
        app.reset_filters()
        root.update()
        app.table.yview_moveto(1)
        root.update()
        uid = ids[-1]
        row = next(row for row in app.row_controls.rows if row.uid==uid)
        assert row.action.winfo_ismapped() and row.tags.winfo_ismapped()
        with patch.object(app,'launch_profile') as launch:
            row.action.invoke()
            launch.assert_called_once_with(uid)
        for key in ('state','tags'):
            app.profile_columns.values[key].set(False)
        app.profile_columns.save()
        root.update()
        assert not row.status.winfo_ismapped() and not row.tags.winfo_ismapped()
        app.table.selection_set(uid)
        root.update()
        assert app.actions.winfo_ismapped()
        app.dismiss_selection.invoke()
        root.update()
        assert not app.actions.winfo_ismapped()
        app.nav['extensions'].invoke()
        root.update()
        assert app.create_button.instate(['disabled'])
        app.directory.table.selection_set(uid)
        root.update()
        assert app.create_button.instate(['!disabled'])
        app.nav['groups'].invoke()
        app.folder_query.set('Group 17')
        root.update()
        assert app.directory.table.get_children()==(names[-1],)
        app.nav['proxies'].invoke()
        root.update()
        assert app.proxy_library_view.empty_action.winfo_ismapped() and app.create_button.instate(['!disabled'])
        app.nav['profiles'].invoke()
        app.focus_search()
        root.update()
        assert app.search.focus_get() is app.search
        app.search.insert(0,'Browser 03')
        root.update()
        assert app.table.get_children()==(ids[3],)
        prefs = app.preferences_window()
        root.update()
        prefs.focus_force()
        root.update()
        prefs.event_generate('<Control-KeyPress>',keycode=0x46)
        root.update()
        settings_search = prefs.focus_get()
        assert settings_search.winfo_toplevel() is prefs
        settings_search.insert(0,'Chromium')
        root.update()
        notebook = next(child for child in settings_search.master.master.winfo_children() if isinstance(child,ttk.Notebook))
        assert notebook.tab(notebook.select(),'text')=='Chromium'
        settings_search.insert('end',' no match')
        root.update()
        assert all(notebook.tab(page,'state')=='disabled' for page in notebook.tabs())
        settings_search.delete(0,'end')
        root.update()
        assert all(notebook.tab(page,'state')=='normal' for page in notebook.tabs())
        prefs.destroy()
        assert not errors, errors
    finally:
        root.destroy()
        store.close()


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
        run(folder)
    print('PASS: narrow layout, group overflow, row actions after scrolling, columns, selection, pages and search')

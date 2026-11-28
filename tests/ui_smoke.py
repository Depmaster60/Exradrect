import tempfile
from pathlib import Path
import tkinter as tk
from exradrect.store import Store
from exradrect.lifecycle import Lifecycle
from exradrect.dashboard import App
from exradrect.platform_win import discover_browser

with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
    store=Store(tmp);store.create_many([{'name':'Рабочая среда','tags':['проверка']}])
    root=tk.Tk();app=App(root,store,Lifecycle(store,discover_browser(),scanner=lambda:[]),'http://127.0.0.1:18743/')
    root.update()
    assert len(app.table.get_children())==1
    app.folder.set('Несуществующая папка');root.update()
    assert len(app.table.get_children())==0
    app.folder.set('Все папки');root.update()
    assert len(app.table.get_children())==1
    app.table.selection_set(app.table.get_children())
    organize=app.organize_window();root.update()
    def descendants(widget):
        for child in widget.winfo_children():
            yield child
            yield from descendants(child)
    controls=list(descendants(organize))
    entries=[c for c in controls if c.winfo_class()=='TEntry']
    entries[0].insert(0,'массовая проверка')
    apply=next(c for c in controls if c.winfo_class()=='TButton' and c.cget('text').startswith('Применить к'))
    assert apply.winfo_rooty()+apply.winfo_height() <= organize.winfo_rooty()+organize.winfo_height()
    apply.invoke();root.update()
    import json
    assert 'массовая проверка' in json.loads(store.list()[0]['config'])['tags']
    app.editor();root.update()
    team=app.team_window();root.update()
    assert team.table.winfo_ismapped()
    assert team.status.get().startswith('Не подключено')
    team.window.destroy()
    for widget in root.winfo_children():
        if isinstance(widget,tk.Toplevel):widget.destroy()
    root.geometry('1100x680');root.update()
    assert app.table.winfo_height()>100
    root.update_idletasks()
    def check_visible(parent):
        for child in parent.winfo_children():
            if child.winfo_class()=='TButton' and child.winfo_ismapped():
                assert child.winfo_rooty()+child.winfo_height() <= root.winfo_rooty()+root.winfo_height(), child.cget('text')
            check_visible(child)
    check_visible(root)
    root.destroy();store.close()
print('PASS: real Tk manager window, populated table, editor and minimum window layout')


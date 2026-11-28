"""Exercise appearance changes in real Tk windows and a freshly opened manager."""
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from exradrect.appearance import Appearance, DARK, LIGHT, palette
from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.store import Store


def find(parent, label):
    for child in parent.winfo_children():
        if 'text' in child.keys() and str(child.cget('text')) == label:
            return child
        result = find(child, label)
        if result is not None:
            return result


def open_app(store):
    root = tk.Tk()
    app = App(root,store,Lifecycle(store,'',scanner=lambda:[]),'')
    root.update()
    return root, app


with tempfile.TemporaryDirectory() as temporary, patch('tkinter.messagebox.showerror',side_effect=AssertionError):
    store = Store(temporary)
    try:
        pid = store.create_many([{'name':'Профиль проверки'}])[0]
        root, app = open_app(store)
        try:
            icon = app.brand_icon
            assert (icon.width(),icon.height()) == (40,40)
            for theme in (LIGHT,DARK):
                tile = tk.PhotoImage(master=root,width=40,height=40)
                tile.put(theme.nav,to=(0,0,40,40))
                background = tile.get(0,0)
                root.tk.call(str(tile),'copy',str(icon),'-compositingrule','overlay')
                assert tile.get(0,0) == tile.get(20,12) == background
                assert tile.get(20,20) == icon.get(20,20) != background
            app.table.selection_set(pid)
            assert app.summary.counts == (0,1,0,0)
            dialog = app.fingerprint_window()
            raw = dialog.controls['arguments']
            raw.insert('1.0','--mute-audio')
            preferences = app.preferences_window()
            for name in ('Тёмная','Океан','Компактные строки таблиц','Сводка профилей в боковой панели','Сохранить'):
                find(preferences,name).invoke()
            root.update()
            assert app.table.selection() == (pid,)
            assert raw.get('1.0','end').strip() == '--mute-audio'
            assert raw.cget('bg') == DARK.surface and raw.cget('fg') == DARK.ink
            assert ttk.Style(root).lookup('FpLight.TEntry','fieldbackground') == DARK.surface
            assert not app.summary.winfo_ismapped()
            assert int(ttk.Style(root).lookup('Treeview','rowheight')) == 33
            assert Appearance.load(app.appearance_path) == Appearance('dark',True,False,'ocean')
            dialog.destroy()
            app.show_proxies()
            app.proxy_library_view.open_import()
            root.update()
            assert str(app.proxy_table.tag_configure('ok','foreground')) == DARK.success
        finally:
            root.destroy()
        root, app = open_app(store)
        try:
            assert palette(root).surface == DARK.surface
            assert app.appearance.accent == 'ocean'
            assert not app.summary.winfo_ismapped()
            preferences = app.preferences_window()
            find(preferences,'Светлая').invoke()
            find(preferences,'Отмена').invoke()
            assert app.appearance.theme == 'dark'
            preferences = app.preferences_window()
            for name in ('Светлая','Ирис','Компактные строки таблиц','Сводка профилей в боковой панели','Сохранить'):
                find(preferences,name).invoke()
            root.update()
            assert palette(root).surface == LIGHT.surface and app.summary.winfo_ismapped()
            assert Appearance.load(app.appearance_path) == Appearance('light')
        finally:
            root.destroy()
    finally:
        store.close()
print('PASS: light/dark themes, accents, density, summary, open editor draft, proxy library, cancel and persistence')

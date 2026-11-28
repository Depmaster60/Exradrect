"""Explicit single-line editing, including Windows shortcuts in Russian layout."""
import tkinter as tk
from tkinter import messagebox
import sys
from .clipboard_win import ClipboardError


def clipboard_text(entry):
    if sys.platform=='win32':
        from .clipboard_win import read_text
        return read_text()
    try: return entry.clipboard_get()
    except tk.TclError: raise ClipboardError('unavailable') from None


def paste_entry(entry,on_paste=None):
    multiline=isinstance(entry,tk.Text)
    if (multiline and str(entry.cget('state'))=='disabled') or (not multiline and (entry.instate(('disabled',)) or entry.instate(('readonly',)))):
        return 'break'
    try:
        text=clipboard_text(entry)
    except ClipboardError as error:
        tr = getattr(entry._root(), 'extrad_translate', str)
        reasons={
            'access_denied':'Windows запретила этому процессу доступ к буферу обмена (код 5).\nЗакройте приложение и запустите launch.cmd обычным двойным щелчком из Проводника.',
            'busy':'Буфер обмена сейчас занят другим приложением. Повторите вставку.',
            'empty':'В буфере нет текста. Сначала скопируйте строку прокси.',
        }
        messagebox.showwarning(tr('Не удалось вставить'),
                               tr(reasons.get(error.code,'Не удалось прочитать текст из буфера обмена.')),
                               parent=entry.winfo_toplevel())
        return 'break'
    if not text: return 'break'
    selected=bool(entry.tag_ranges('sel')) if multiline else entry.selection_present()
    if selected:
        index=entry.index('sel.first')
        entry.delete('sel.first','sel.last')
    else:
        index=entry.index('insert')
    entry.insert(index,text)
    if multiline:entry.mark_set('insert',str(index)+' + '+str(len(text))+' chars')
    else:entry.icursor(index+len(text))
    if on_paste:on_paste()
    return 'break'


def install_entry_editing(entry,on_paste=None):
    entry.configure(exportselection=False)
    tr = getattr(entry._root(), 'extrad_translate', str)
    def paste():
        return paste_entry(entry,on_paste)
    def select_all():
        if isinstance(entry,tk.Text):entry.tag_add('sel','1.0','end-1c');entry.mark_set('insert','end-1c')
        else:entry.selection_range(0,'end');entry.icursor('end')
        return 'break'
    def control(event):
        # Windows keycodes identify the physical A/V keys in either layout.
        if event.keycode==86 or event.keysym.lower() in ('v','cyrillic_em'):
            return paste()
        if event.keycode==65 or event.keysym.lower() in ('a','cyrillic_ef'):
            return select_all()
    entry.bind('<Control-KeyPress>',control)
    entry.bind('<Shift-Insert>',lambda _:paste())
    entry.bind('<<Paste>>',lambda _:paste())
    menu=tk.Menu(entry,tearoff=False)
    menu.add_command(label=tr('Вставить'),command=paste)
    menu.add_separator()
    menu.add_command(label=tr('Выделить всё'),command=select_all)
    def popup(event):
        entry.focus_set()
        try: menu.tk_popup(event.x_root,event.y_root)
        finally: menu.grab_release()
        return 'break'
    entry.bind('<Button-3>',popup)
    return menu

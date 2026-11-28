"""Real Tk editing with an explicit clipboard boundary; no OS-read claim."""
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import patch
from exradrect.clipboard_win import ClipboardError
from exradrect.entry_edit import install_entry_editing, paste_entry
from exradrect.proxy_ui import open_proxy_check


root=tk.Tk()
contents=['']
warnings=[]
reader=patch('exradrect.clipboard_win.read_text',side_effect=lambda:contents[0])
warning=patch('exradrect.entry_edit.messagebox.showwarning',side_effect=lambda *args,**kwargs:warnings.append(args))
reader.start(); warning.start()
try:
    entry=ttk.Entry(root,show='•'); entry.pack()
    menu=install_entry_editing(entry)
    root.update(); entry.focus_force(); root.update()
    def clipboard(text):
        contents[0]=text
    def reset():
        entry.delete(0,'end'); entry.selection_clear(); entry.icursor(0)
    clipboard('example.test:1081:account:FAKE-PASSWORD')
    for sequence in ('<<Paste>>','<Shift-Insert>'):
        reset(); entry.event_generate(sequence); root.update()
        assert entry.get()=='example.test:1081:account:FAKE-PASSWORD',sequence
    reset(); entry.event_generate('<Control-KeyPress>',keycode=86); root.update()
    assert entry.get()=='example.test:1081:account:FAKE-PASSWORD'
    entry.selection_range(0,'end'); clipboard('replacement')
    menu.invoke(0); root.update(); assert entry.get()=='replacement'
    entry.selection_clear(); entry.icursor(3); clipboard('X')
    paste_entry(entry); assert entry.get()=='repXlacement'
    menu.invoke(2); assert entry.selection_present()
    entry.state(['disabled']); clipboard('ignored'); menu.invoke(0)
    assert entry.get()=='repXlacement'
    entry.state(['!disabled']); entry.selection_clear()
    clipboard(''); paste_entry(entry)
    assert entry.get()=='repXlacement'
    check=open_proxy_check(SimpleNamespace(root=root))
    root.update()
    def descendants(widget):
        for child in widget.winfo_children():
            yield child
            yield from descendants(child)
    entries=[w for w in descendants(check) if w.winfo_class()=='TEntry']
    clipboard('dummy')
    for field in entries:
        field.event_generate('<<Paste>>'); root.update()
        assert field.get()=='dummy'
    raw=entries[0]; raw.selection_range(0,'end'); clipboard('pasted-by-button')
    next(w for w in descendants(check) if w.winfo_class()=='TButton' and w.cget('text')=='Вставить').invoke()
    assert raw.get()=='pasted-by-button'
    with patch('exradrect.clipboard_win.read_text',side_effect=ClipboardError('access_denied')):
        paste_entry(raw)
    assert warnings and 'код 5' in warnings[-1][1]
    assert raw.get()=='pasted-by-button'
    check.destroy()
    multiline=tk.Text(root);multiline.pack();install_entry_editing(multiline)
    multiline.insert('1.0','old text');multiline.tag_add('sel','1.0','end-1c')
    clipboard('https://one.test/\nhttps://two.test/');paste_entry(multiline)
    assert multiline.get('1.0','end-1c')=='https://one.test/\nhttps://two.test/'
    print('PASS: real Tk editing, mocked clipboard boundary, access-denied message, masked fields, selection replacement, menu and Paste button; OS clipboard access NOT verified')
finally:
    reader.stop(); warning.stop(); root.destroy()

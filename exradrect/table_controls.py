"""Saved column visibility shared by manager tables."""
import json
import tkinter as tk
from tkinter import ttk
from .archives import atomic_write


def managed_table(parent, columns, translate, sort, *, selectmode='extended', fixed=(), horizontal=True):
    table = ttk.Treeview(parent, columns=[key for key, _, _ in columns],
                         show='headings', selectmode=selectmode, height=4)
    for key, label, width in columns:
        table.heading(key, text=translate(label), anchor='center' if key == 'check' else 'w',
                      command=lambda column=key: sort(column))
        table.column(key, width=width, minwidth=width if key in fixed else 64,
                     stretch=key not in fixed, anchor='center' if key == 'check' else 'w')
    vertical = ttk.Scrollbar(parent, orient='vertical', command=table.yview)
    table.configure(yscrollcommand=vertical.set)
    vertical.pack(side='right', fill='y')
    if horizontal:
        scrollbar = ttk.Scrollbar(parent, orient='horizontal', command=table.xview)
        table.configure(xscrollcommand=scrollbar.set)
        scrollbar.pack(side='bottom', fill='x')
    table.pack(fill='both', expand=True)
    return table


class TableColumns:
    def __init__(self,parent,table,path,required,*,default_hidden=()):
        self.table=table
        self.path=path
        keys=tuple(table['columns'])
        try:
            hidden=json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(hidden,list):hidden=default_hidden
        except (ValueError,OSError):
            hidden=default_hidden
        self.values={key:tk.BooleanVar(parent,value=key in required or key not in hidden) for key in keys}
        self.menu=tk.Menu(parent,tearoff=False)
        for key in keys:
            if key not in required:
                self.menu.add_checkbutton(label=table.heading(key,'text'),variable=self.values[key],command=self.save)
        self.apply()

    def apply(self):
        self.table.configure(displaycolumns=[key for key,value in self.values.items() if value.get()])

    def save(self):
        hidden=[key for key,value in self.values.items() if not value.get()]
        atomic_write(self.path,json.dumps(hidden).encode())
        self.apply()

    def button(self,parent):
        tr=getattr(parent._root(),'extrad_translate',str)
        return ttk.Menubutton(parent,text=tr('Столбцы'),menu=self.menu)

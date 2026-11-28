"""Saved column visibility shared by manager tables."""
import json
import tkinter as tk
from tkinter import ttk
from .archives import atomic_write


def managed_table(parent, columns, translate, sort, *, selectmode='extended', fixed=(), horizontal=True):
    frame = ttk.Frame(parent)
    frame.pack(fill='both', expand=True)
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    table = ttk.Treeview(frame, columns=[key for key, _, _ in columns],
                         show='headings', selectmode=selectmode, height=4)
    for key, label, width in columns:
        table.heading(key, text=translate(label), anchor='center' if key in ('check','action','menu') else 'w',
                      command=lambda column=key: sort(column))
        table.column(key, width=width, minwidth=width if key in fixed else 64,
                     stretch=key not in fixed, anchor='center' if key in ('check','action','menu') else 'w')
    table.grid(row=0, column=0, sticky='nsew')

    def scrollbar(axis, row, column, sticky):
        scroll = ttk.Scrollbar(frame, orient=axis, command=table.xview if axis=='horizontal' else table.yview)
        scroll.grid(row=row, column=column, sticky=sticky)
        position = None

        def update(first, last):
            nonlocal position
            if position == (first, last):
                return
            position = first, last
            scroll.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                scroll.grid_remove()
            else:
                scroll.grid()
            table.event_generate('<<TableViewport>>', when='tail')

        return update

    table.configure(yscrollcommand=scrollbar('vertical',0,1,'ns'))
    if horizontal:
        table.configure(xscrollcommand=scrollbar('horizontal',1,0,'ew'))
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
        self.table.event_generate('<<TableViewport>>',when='tail')

    def save(self):
        hidden=[key for key,value in self.values.items() if not value.get()]
        atomic_write(self.path,json.dumps(hidden).encode())
        self.apply()

    def button(self,parent):
        tr=getattr(parent._root(),'extrad_translate',str)
        from .ui_components import tool_menu
        return tool_menu(parent,tr('Вид'),'sliders-horizontal',self.menu)

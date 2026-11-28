"""Group navigation and profile-scoped Chromium extension management."""
from collections import Counter
import json
import tkinter as tk
from tkinter import ttk
from .table_controls import managed_table

class Directory(ttk.Frame):
    def __init__(self,parent,app,page):
        super().__init__(parent,padding=(20,0,20,12))
        self.app,self.page=app,page
        self.query=tk.StringVar(self)
        self.controls = []
        top=ttk.Frame(self);top.pack(fill='x',pady=(0,12))
        ttk.Label(top,text=self.app.tr('Поиск')).pack(side='left',padx=(0,8))
        self.search=ttk.Entry(top,textvariable=self.query)
        self.search.pack(side='left',fill='x',expand=True)
        if page=='groups':
            for label,command in [('Открыть',self.open),('Изменить',self.edit),('Удалить',self.remove)]:
                button = ttk.Button(top,text=self.app.tr(label),command=lambda fn=command:app.guard(fn))
                button.pack(side='left',padx=(6,0))
                self.controls.append(button)
        self.headers=('Группа','Профилей') if page=='groups' else ('Профиль','Состояние')
        self.sort_key='name';self.descending=False
        columns = [('name', self.headers[0], 320), ('value', self.headers[1], 180)]
        self.table = managed_table(self, columns, app.tr, self.sort, selectmode='browse',
                                   fixed=('value',), horizontal=False)
        self.hint=ttk.Label(self,anchor='center',padding=12,wraplength=430)
        self.table.bind('<Double-1>',lambda event:app.guard(self.open) if self.table.identify_row(event.y) else None)
        self.table.bind('<Return>',lambda _:app.guard(self.open))
        self.menu = tk.Menu(self, tearoff=False)
        actions = [('Открыть', self.open), ('Изменить', self.edit), ('Удалить', self.remove)] if page=='groups' else [('Открыть расширения', self.open)]
        for label, action in actions:
            self.menu.add_command(label=app.tr(label),command=lambda fn=action:app.guard(fn))
        self.table.bind('<Button-3>', self.open_menu)
        self.table.bind('<Shift-F10>', self.open_menu)
        self.table.bind('<<TreeviewSelect>>', lambda _:self.sync_actions())
        self.query.trace_add('write',lambda *_:self.refresh())

    def sort(self,key):
        self.descending=not self.descending if self.sort_key==key else False
        self.sort_key=key;self.refresh()

    def refresh(self):
        app=self.app
        profiles=app.store.list()
        if self.page=='groups':
            counts=Counter(json.loads(row['config'])['folder'] for row in profiles)
            marks={r[0]:(r[1],r[2]) for r in app.store.db.execute('SELECT name,icon,color FROM workspace_folders')}
            names=(set(counts)|set(marks)|{json.loads(r['config'])['folder'] for r in app.store.list(True)})-{''}
            app.folder_marks=marks;app._folder_names=sorted(names)
            rows=[(name,name,counts[name]) for name in names]
        else:
            rows=[(r['id'],json.loads(r['config'])['name'],app.states[r['state']]) for r in profiles]
        rows=[r for r in rows if self.query.get().casefold() in r[1].casefold()]
        rows.sort(key=lambda r:r[1].casefold() if self.sort_key=='name' else r[2],reverse=self.descending)
        order=[]
        for key,name,value in rows:
            order.append(key)
            if self.table.exists(key):self.table.item(key,values=(name,value))
            else:self.table.insert('','end',iid=key,values=(name,value))
        removed=set(self.table.get_children())-set(order)
        if removed:self.table.delete(*removed)
        if tuple(order)!=self.table.get_children():self.table.set_children('',*order)
        if rows:self.hint.place_forget()
        else:
            self.hint.configure(text=app.tr('Нет совпадений' if self.query.get() else
                                'Создайте группу для профилей.' if self.page=='groups' else
                                'Создайте профиль, чтобы установить расширения в его Chromium.'))
            self.hint.place(relx=.5,rely=.48,anchor='center')
        app.counter.set(app.tr('Групп' if self.page=='groups' else 'Профилей')+': '+str(len(rows)))
        self.sync_actions()

    def sync_actions(self):
        for button in self.controls:
            button.state(['!disabled' if self.table.selection() else 'disabled'])

    def open_menu(self, event):
        if event.type == tk.EventType.ButtonPress:
            row = self.table.identify_row(event.y)
            if not row:
                return 'break'
            self.table.selection_set(row)
        selected = self.table.selection()
        if selected:
            box = self.table.bbox(selected[0])
            x = event.x_root if event.type == tk.EventType.ButtonPress else self.table.winfo_rootx()
            y = event.y_root if event.type == tk.EventType.ButtonPress else self.table.winfo_rooty() + (box[1] if box else 0)
            try:
                self.menu.tk_popup(x, y)
            finally:
                self.menu.grab_release()
        return 'break'

    def selected(self):
        selection=self.table.selection()
        if not selection:raise ValueError('Выберите строку в таблице.')
        return selection[0]

    def open(self):
        key=self.selected()
        if self.page=='groups':
            self.app.reset_filters();self.app.folder.set(key);self.app.mode(False)
        else:
            controller=self.app.life.controllers.get(key)
            if controller and controller.process.poll() is None:
                controller.open_url('chrome://extensions/')
            elif self.app.store.get(key)['state']=='running':
                raise ValueError('Откройте chrome://extensions/ в окне запущенного профиля или закройте его и повторите.')
            else:
                self.app.launch_profile(key,extensions=True)

    def edit(self):
        return self.app._folder_editor(self.selected())

    def remove(self):
        self.app.folder.set(self.selected())
        self.app.delete_folder()

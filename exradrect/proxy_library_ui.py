"""Light proxy catalogue and bulk import, with bounded background checks."""
from .appearance import palette
import json
import queue
import sqlite3
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from .proxy_library import (IMPORT_LIMIT_ERROR, MAX_IMPORT_ROWS, ProxyLibrary,
                            parse_import, preview_proxy_text)
from .proxy_geo import diagnose_proxy
from datetime import datetime
from .model import proxy_uri
from .proxy_check import ProxyInput, ip_version, parse_proxy
from .entry_edit import install_entry_editing, paste_entry
from .table_controls import TableColumns, managed_table
from .ui_components import SearchBox, center_dialog, dialog_heading, icon, tool_button, tool_menu


class ProxyLibraryView(ttk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent)
        self.app=app;self.library=ProxyLibrary(app.store);self.rows={};self.undo=[]
        self.sort_column = None
        self.sort_reverse = False
        self._display = {}
        self._checked_ids = set()
        self.query=tk.StringVar();self.filter=tk.StringVar(value='Все');self.info=tk.StringVar()
        self.busy=False;self.pending=set();self.results=queue.Queue();self.remaining=0
        self.unsaved = 0
        self.profile_results = {}
        top = ttk.Frame(self, padding=(0,13,0,12))
        top.pack(fill='x')
        search_box = SearchBox(top,self.query,app.tr('Найти прокси…'))
        search_box.pack(side='left',padx=(0,8))
        self.search = search_box.entry
        filters = ('Все','Импортированные','Из профилей','Рабочие','С ошибкой','Не проверен','Проверяется…',
                   'Выходной IPv4','Выходной IPv6')
        self.filter_menu = tk.Menu(top, tearoff=False)
        for label in filters:
            self.filter_menu.add_radiobutton(label=app.tr(label),variable=self.filter,value=label)
        self.filter_button = tool_menu(top,app.tr('Фильтры'),'list-filter',self.filter_menu)
        self.filter_button.pack(side='left')
        ttk.Label(top,textvariable=app.counter,style='Muted.TLabel').pack(side='left',padx=10)
        footer = ttk.Frame(self)
        footer.pack(side='bottom',fill='x',pady=(6,0))
        self.diagnostics = tool_button(footer,app.tr('Диагностика'),'info',lambda:app.guard(app.probe_route))
        self.diagnostics.pack(side='right')
        ttk.Label(footer,text=app.tr('Внешний IP проверяется через выбранный прокси с помощью ipify.'),
                  style='Muted.TLabel',wraplength=400).pack(side='left')
        tools = self.tools = ttk.Frame(self, style='Dock.TFrame', padding=(8,6))
        ttk.Label(tools,textvariable=self.info,background=palette(self).inset).pack(side='left',padx=(4,8))
        self.check_button = tool_button(tools,app.tr('Проверить прокси'),'play',lambda:app.guard(self.check),style='Dock.TButton')
        self.check_button.pack(side='left')
        self.assign_button = tool_button(tools,app.tr('Назначить профилю'),'user-round',lambda:app.guard(self.assign),style='Dock.TButton')
        self.assign_button.pack(side='left',padx=4)
        self.edit_button = tool_button(tools,app.tr('Изменить'),'pencil',lambda:app.guard(self.edit),only_icon=True,style='Dock.TButton')
        self.edit_button.pack(side='left')
        extras = tk.Menu(tools, tearoff=False)
        self.extras = extras
        for label, action in [('Результат проверки',self.details),('Экспорт',self.export),
                              ('Удалить',self.remove),('Отменить удаление',self.restore)]:
            extras.add_command(label=app.tr(label),command=lambda fn=action:app.guard(fn))
        tool_menu(tools,app.tr('Ещё'),'ellipsis',extras).pack(side='left',padx=4)
        tool_button(tools,app.tr('Снять выделение'),'x',
                    lambda:self.table.selection_remove(self.table.selection()),
                    only_icon=True,style='Dock.TButton').pack(side='left')
        self.undo_button = tool_button(footer,app.tr('Отменить удаление'),'rotate-ccw',lambda:app.guard(self.restore))
        area = self.table_area = ttk.Frame(self)
        area.pack(fill='both',expand=True)
        columns=[('check','☐',38),('address','Адрес прокси',205),('type','Протокол',88),
            ('status','Статус',148),('ip','Исходящий IP',126),('place','Местоположение',140),
            ('count','Профилей',80),('checked','Последняя проверка',150),
            ('profiles','Профили с этим адресом',170),('tags','Теги',130),('note','Заметка',180),('id','ID',65)]
        self.table = managed_table(area, columns, app.tr, self.sort, fixed=('check',))
        self.column_settings=TableColumns(top,self.table,app.store.root/'proxy-columns.json',
            {'address','check','status'},default_hidden=('id','tags','profiles','note'))
        self.column_settings.button(top).pack(side='right')
        sort_menu = tk.Menu(top,tearoff=False)
        for key,label,_ in columns[1:]:
            sort_menu.add_command(label=app.tr(label),command=lambda col=key:self.sort(col))
        self.sort_button = tool_menu(top,app.tr('Сортировка'),'arrow-down-up',sort_menu)
        self.sort_button.pack(side='right',padx=6)
        self.table.heading('check',command=self.toggle_all)
        self.table.tag_configure('pending',foreground=palette(self).warning);self.table.tag_configure('ok',foreground=palette(self).success);self.table.tag_configure('bad',foreground=palette(self).danger)
        self.table.tag_configure('unchecked',foreground=palette(self).muted)
        self.empty = ttk.Frame(area,padding=14)
        ttk.Label(self.empty,image=icon(self,'wifi',32)).pack()
        self.empty_label = ttk.Label(self.empty,anchor='center',style='Section.TLabel')
        self.empty_label.pack(pady=(8,12))
        self.empty_action = ttk.Button(self.empty)
        self.empty_action.pack()
        self.table.bind('<Button-1>',self.checkbox)
        self.table.bind('<<TreeviewSelect>>',lambda _:self.selection())
        self.table.bind('<Double-1>',lambda event:app.guard(self.details) if self.table.identify_row(event.y) else None)
        self.table.bind('<Return>',lambda _:app.guard(self.details))
        self.table.bind('<Button-3>',self.menu)
        self.table.bind('<Shift-F10>',self.menu)
        self.table.bind('<KeyPress-Menu>',self.menu)
        self.context = tk.Menu(self,tearoff=False)
        for label,action in [('Проверить прокси',self.check),('Назначить профилю',self.assign),
                             ('Изменить',self.edit),('Результат проверки',self.details),('Удалить',self.remove)]:
            self.context.add_command(label=app.tr(label),command=lambda fn=action:app.guard(fn))
        self.table.bind('<Control-a>',lambda _:self.toggle_all())
        self.query.trace_add('write',lambda *_:self.refresh())
        self.filter.trace_add('write',lambda *_:self.refresh())
        self.progress=ttk.Progressbar(self,mode='determinate')
        self.refresh()

    def selected(self,one=False):
        ids=self.table.selection()
        if not ids or (one and len(ids)!=1):
            raise ValueError('Выберите один прокси.' if one else 'Выберите прокси в таблице.')
        return [self.rows[i] for i in ids]

    def refresh(self):
        selected=set(self.table.selection())
        display = {}
        self.rows={}
        from .proxy_geo import profile_proxy
        profiles=self.app.store.list();catalog=self.library.rows();groups={}
        endpoint_by_group={}
        for p in profiles:
            c=json.loads(p['config']);endpoint=c['proxy']
            if endpoint:
                try:
                    key=profile_proxy(self.app.store,p['id'],endpoint).identity()
                except ValueError:
                    key=p['id']
                endpoint_by_group[key]=endpoint
                groups.setdefault(key,[]).append((p['id'],c['name']))
        represented=set()
        entries=[]
        linked_addresses={key[:3] for key in groups if isinstance(key, tuple)}
        for r in catalog:
            try:
                endpoint=r['endpoint']
                if endpoint['auth']=='managed':
                    public_key = ProxyInput(endpoint['scheme'], endpoint['host'], endpoint['port']).identity()[:3]
                    key=(self.library.credentials(r['id']).identity() if public_key in linked_addresses else None)
                else:
                    key=profile_proxy(self.app.store,None,endpoint).identity()
            except ValueError:
                key=None
            represented.add(key)
            entries.append(dict(r,key=str(r['id']),profiles=groups.get(key,[]),kind='Импортирован'))
        for key,linked in groups.items():
            if key not in represented:
                entries.append(dict(key='p:'+linked[0][0],id='—',endpoint=endpoint_by_group[key],tags=[],note='',result={},
                    profiles=linked,kind='Из профиля',revision=0,modified=self.app.store.get(linked[0][0])['modified']))
        for r in entries:
            if r['kind']=='Из профиля':
                cached=self.profile_results.get(r['key'])
                if cached and cached[0]==r['endpoint'] and cached[1]==r['modified']:r['result']=cached[2]
        query=self.query.get().casefold();mode=self.filter.get()
        for r in entries:
            result=r['result'];address=proxy_uri(r['endpoint'])
            if mode=='Импортированные' and r['kind']!='Импортирован':continue
            if mode=='Из профилей' and not r['profiles']:continue
            if mode in ('Выходной IPv4', 'Выходной IPv6') and ip_version(result.get('external_ip')) != int(mode[-1]):
                continue
            key = r['key']
            pending = key in self.pending
            status_filter = 'Проверяется…' if pending else 'Рабочие' if result.get('ok') else 'С ошибкой' if result else 'Не проверен'
            if mode in ('Рабочие','С ошибкой','Не проверен','Проверяется…') and mode != status_filter:
                continue
            place = ', '.join(filter(None, (result.get('country') or result.get('country_code'),
                                              result.get('region'), result.get('city'))))
            searchable = [address, r['note'], *r['tags'], result.get('external_ip') or '',
                          place, *(p[1] for p in r['profiles'])]
            if query not in ' '.join(searchable).casefold():
                continue
            status=self.app.tr('Работает · {ms} мс').format(ms=result.get('elapsed_ms',0)) if status_filter=='Рабочие' else self.app.tr(status_filter)
            self.rows[r['key']]=r
            values=(address,r['endpoint']['scheme'].upper(),status,result.get('external_ip') or '—',
                    place or self.app.tr(result.get('geo_status','—')),len(r['profiles']),
                    datetime.fromtimestamp(result['checked_at']).strftime('%d.%m.%Y %H:%M') if result.get('checked_at') else '—',
                    ', '.join(p[1] for p in r['profiles']) or '—',', '.join(r['tags']),r['note'] or '—',r['id'])
            tags=('pending',) if key in self.pending else ('ok',) if result.get('ok') else ('bad',) if result else ('unchecked',)
            display[key] = (values,tags)
            if self._display.get(key) != display[key]:
                cells=('☑' if key in selected else '☐',*values)
                if key in self._display:
                    self.table.item(key,values=cells,tags=tags)
                else:
                    self.table.insert('','end',iid=key,values=cells,tags=tags)
        removed = self._display.keys()-display.keys()
        if removed:
            self.table.delete(*removed)
        self._display = display
        if display:self.empty.place_forget()
        else:
            filtered = bool(query or mode!='Все')
            self.empty_label.configure(text=self.app.tr('Нет совпадений' if filtered else 'Добавьте первый прокси или импортируйте список.'))
            self.empty_action.configure(text=self.app.tr('Сбросить фильтры' if filtered else 'Импорт прокси'),
                                        command=self.reset_filters if filtered else lambda:self.app.guard(self.open_import))
            self.empty.place(relx=.5,rely=.5,anchor='center')
        self.filter_button.configure(text=self.app.tr(mode if mode!='Все' else 'Фильтры'))
        self._order_rows()
        self.selection()
        if self.app.page == 'proxies':
            self.app.counter.set(self.app.tr('Показано {count} из {total}').format(count=len(self.rows),total=len(entries)))

    def selection(self):
        ids=set(self.table.selection())
        if ids:
            self.tools.pack(side='bottom',pady=(7,2),before=self.table_area)
        else:
            self.tools.pack_forget()
        if self.undo:
            self.undo_button.pack(side='right',padx=6)
        else:
            self.undo_button.pack_forget()
        self.diagnostics.state(['disabled' if len(ids)>1 else '!disabled'])
        for uid in self._checked_ids ^ ids:
            if uid in self.rows:
                self.table.set(uid,'check','☑' if uid in ids else '☐')
        self._checked_ids = ids
        self.table.heading('check',text='☑' if ids and len(ids)==len(self.rows) else '☐')
        self.check_button.state(['!disabled' if ids and not self.busy else 'disabled'])
        for button in (self.assign_button,self.edit_button):
            button.state(['!disabled' if len(ids)==1 else 'disabled'])
        self.extras.entryconfigure(0,state='normal' if len(ids)==1 else 'disabled')
        self.extras.entryconfigure(1,state='normal' if ids else 'disabled')
        can_remove = ids and all(self.rows[uid]['kind']=='Импортирован' for uid in ids if uid in self.rows)
        self.extras.entryconfigure(2,state='normal' if can_remove else 'disabled')
        self.extras.entryconfigure(3,state='normal' if self.undo else 'disabled')
        self.info.set(self.app.tr('Выбрано: {count}').format(count=len(ids)) if ids else '')

    def reset_filters(self):
        self.query.set('')
        self.filter.set('Все')

    def checkbox(self,event):
        uid=self.table.identify_row(event.y)
        if uid and self.table.identify_column(event.x)=='#1':
            if uid in self.table.selection():self.table.selection_remove(uid)
            else:self.table.selection_add(uid)
            self.selection();return 'break'

    def toggle_all(self):
        ids=self.table.get_children()
        if len(ids)==len(self.table.selection()):self.table.selection_remove(*ids)
        else:self.table.selection_set(ids)
        self.selection();return 'break'

    def sort(self,column):
        self.sort_reverse = not self.sort_reverse if self.sort_column == column else False
        self.sort_column = column
        self.sort_button.configure(text=self.app.tr('Сортировка')+(' ↓' if self.sort_reverse else ' ↑'))
        self._order_rows()

    def _order_rows(self):
        order = list(self.rows)
        if self.sort_column:
            index = tuple(self.table['columns']).index(self.sort_column)-1
            def sort_value(key):
                value = self._display[key][0][index]
                if self.sort_column=='status':
                    status = self._display[key][1][0]
                    elapsed = self.rows[key]['result'].get('elapsed_ms', 0)
                    return ('ok','pending','unchecked','bad').index(status), elapsed
                if self.sort_column=='checked':
                    return self.rows[key]['result'].get('checked_at',0)
                if self.sort_column in ('id','count'):
                    return int(value) if str(value).isdigit() else -1
                return str(value).casefold()
            order.sort(key=sort_value,reverse=self.sort_reverse)
        if tuple(order) != self.table.get_children():
            self.table.set_children('',*order)

    def credentials(self,row):
        if row['kind']=='Импортирован':return self.library.credentials(row['id'])
        from .proxy_geo import profile_proxy
        return profile_proxy(self.app.store,row['profiles'][0][0],row['endpoint'])

    def check(self):
        if self.busy:raise ValueError('Дождитесь завершения текущей проверки.')
        rows=self.selected()
        tasks=queue.Queue()
        for row in rows:
            try:tasks.put((row,self.credentials(row)))
            except ValueError:
                self.results.put((row,{'ok':False,'error_code':'credentials_unavailable','checked_at':datetime.now().timestamp()}))
        self.busy=True;self.remaining=len(rows);self.pending={r['key'] for r in rows}
        self.unsaved = 0
        self.progress.configure(maximum=len(rows),value=0)
        self.progress.pack(fill='x',side='bottom',before=self.empty.master)
        def work():
            while True:
                try:r,p=tasks.get_nowait()
                except queue.Empty:return
                try:
                    result=diagnose_proxy(p)
                except Exception:result={'ok':False,'error_code':'check_failed','checked_at':datetime.now().timestamp()}
                self.results.put((r,result))
        for _ in range(min(4,tasks.qsize())):threading.Thread(target=work,daemon=True,name='proxy-library-check').start()
        self.refresh();self.after(100,self.collect)

    def collect(self):
        changed = False
        while True:
            try:r,result=self.results.get_nowait()
            except queue.Empty:break
            changed = True
            if r['kind']=='Импортирован':
                try:
                    self.library.checked(r['id'],r['revision'],result)
                except sqlite3.Error:
                    self.unsaved += 1
            else:
                self.profile_results[r['key']]=(r['endpoint'],r['modified'],result)
            self.pending.discard(r['key']);self.remaining-=1
        if changed:
            self.progress.configure(value=self.progress['maximum']-self.remaining)
        if self.remaining:self.after(100,self.collect)
        else:
            self.busy=False
            self.progress.pack_forget()
            if self.unsaved:
                self.app.message.set(self.app.tr('Не удалось сохранить результаты проверок: {count}.').format(count=self.unsaved))
            else:
                self.app.message.set(self.app.tr('Проверка прокси завершена.'))
        if changed:
            self.refresh()

    def open_add(self):
        tr = self.app.tr
        w = tk.Toplevel(self)
        w.title(tr('Добавить прокси'))
        w.transient(self.app.root)
        w.minsize(480,340)
        center_dialog(w,self.app.root)
        body = ttk.Frame(w, padding=24)
        body.pack(fill='both', expand=True)
        dialog_heading(body,tr('Добавить прокси'),'wifi')
        raw, address, login, password = (tk.StringVar(w) for _ in range(4))
        scheme = tk.StringVar(w, value='http')
        feedback = tk.StringVar(w)
        address_label = tk.StringVar(w, tr('Адрес (host:port)'))
        ttk.Label(body, text=tr('Строка прокси')).pack(anchor='w')
        paste_row = ttk.Frame(body)
        paste_row.pack(fill='x', pady=(4,12))
        paste_field = ttk.Entry(paste_row, textvariable=raw, show='•')
        paste_field.pack(side='left', fill='x', expand=True)
        ttk.Button(paste_row, text=tr('Вставить'),
                   command=lambda:paste_entry(paste_field,fill_from_paste)).pack(side='left', padx=(8,0))
        grid = ttk.Frame(body)
        grid.pack(fill='x')
        grid.columnconfigure(0,weight=1)
        grid.columnconfigure(1,weight=2)
        ttk.Label(grid,text=tr('Протокол')).grid(row=0,column=0,sticky='w')
        ttk.Combobox(grid,textvariable=scheme,state='readonly',width=12,
                     values=('http','https','socks4','socks5')).grid(row=1,column=0,sticky='ew',padx=(0,10),pady=(3,9))
        for row,col,label,var,mask in [(0,1,'Адрес (host:port)',address,''),
                                        (2,0,'Логин / User ID',login,''),(2,1,'Пароль',password,'•')]:
            label_options = {'textvariable': address_label} if var is address else {'text': tr(label)}
            ttk.Label(grid,**label_options).grid(row=row,column=col,sticky='w')
            entry = ttk.Entry(grid,textvariable=var,show=mask)
            entry.grid(row=row+1,column=col,sticky='ew',padx=(0,10 if col==0 else 0),pady=(3,9))
            install_entry_editing(entry)

        def show_address_family(*_):
            try:
                host = parse_proxy(address.get(), scheme.get()).host
            except ValueError:
                host = None
            version = ip_version(host)
            address_label.set(tr('Адрес IPv{version} и порт').format(version=version)
                              if version else tr('Адрес (host:port)'))

        address.trace_add('write', show_address_family)

        def fill_from_paste(*_):
            if not raw.get():
                return True
            try:
                proxy = parse_proxy(raw.get(), scheme.get())
            except ValueError as error:
                feedback.set(tr(str(error)))
                return False
            scheme.set(proxy.scheme)
            address.set(proxy_uri(proxy.public()).partition('://')[2])
            login.set(proxy.username)
            password.set(proxy.password)
            raw.set('')
            feedback.set('')
            return True

        install_entry_editing(paste_field, on_paste=fill_from_paste)
        paste_field.bind('<Return>', fill_from_paste)
        ttk.Label(body,textvariable=feedback,foreground=palette(self).danger,wraplength=470).pack(anchor='w')
        footer = ttk.Frame(body)
        footer.pack(side='bottom',fill='x',pady=(12,0))
        def save():
            if not fill_from_paste():
                return
            proxy = parse_proxy(address.get(), scheme.get(), login.get(), password.get())
            added, _ = self.library.add([(proxy, [], '', '')])
            if not added:
                raise ValueError(tr('Такой прокси уже есть в библиотеке.'))
            password.set('')
            w.destroy()
            self.refresh()
            self.app.message.set(tr('Прокси добавлен.'))
        ttk.Button(footer,text=tr('Добавить'),style='Accent.TButton',command=lambda:self.app.guard(save)).pack(side='right')
        ttk.Button(footer,text=tr('Отмена'),command=w.destroy).pack(side='right',padx=(0,8))
        w.bind('<Escape>',lambda _:w.destroy())
        w.after_idle(paste_field.focus_set)
        return w

    def open_import(self):
        tr = self.app.tr
        from .proxy_files import load_proxy_file

        w=tk.Toplevel(self)
        w.title(self.app.tr('Импорт прокси'))
        w.transient(self.app.root)
        w.geometry('980x620')
        w.minsize(790,550)
        center_dialog(w,self.app.root)
        w.configure(bg=palette(self).surface)
        body=ttk.Frame(w,padding=18);body.pack(fill='both',expand=True)
        dialog_heading(body,tr('Импорт прокси'),'upload')
        upper=ttk.Frame(body);upper.pack(fill='x')
        tk.Label(upper,text=self.app.tr('Один прокси на строку. Для SOCKS4 укажите только User ID.\n\nhost:port\nhost:port:login:password\nsocks5://login:password@host:port\n[2001:db8::1]:1080'),
            bg=palette(self).panel,fg=palette(self).ink,justify='left',padx=15,pady=15,font=('Segoe UI',10)).pack(side='left',fill='y',padx=(0,15))
        right=ttk.Frame(upper);right.pack(side='left',fill='both',expand=True)
        controls=ttk.Frame(right);controls.pack(fill='x')
        scheme=tk.StringVar(value='socks5');tags=tk.StringVar();dedup=tk.BooleanVar(value=True)
        ttk.Label(controls,text=self.app.tr('Протокол для адреса без схемы')).pack(side='left',padx=5)
        types=ttk.Menubutton(controls,textvariable=scheme,width=12)
        types_menu=tk.Menu(types,tearoff=False)
        for value in ('socks5','socks4','https','http'):types_menu.add_radiobutton(label=value.upper(),variable=scheme,value=value)
        types.configure(menu=types_menu);types.pack(side='left')
        ttk.Label(right,text=self.app.tr('Теги через запятую')).pack(anchor='w',pady=(12,3))
        tags_entry=ttk.Entry(right,textvariable=tags);tags_entry.pack(fill='x')
        install_entry_editing(tags_entry)
        raw=tk.Text(right,height=6,wrap='none',relief='flat',bd=0,padx=7,pady=5,font=('Consolas',11),
                    bg=palette(self).surface,highlightbackground=palette(self).line,highlightcolor=palette(self).accent,highlightthickness=1)
        raw.pack(fill='both',expand=True,pady=(10,0))
        install_entry_editing(raw)
        w.after_idle(raw.focus_set)
        controls=ttk.Frame(body);controls.pack(fill='x',pady=12)
        status = tk.StringVar()
        sources = []
        preview_frame = ttk.Frame(body)
        columns = (
            ('source','Источник',125), ('line','Строка',60), ('type','Тип',60),
            ('host','Хост',140), ('port','Порт',55), ('auth','Авторизация',96),
            ('detail','Ошибка или заметка',300),
        )
        table = ttk.Treeview(preview_frame, columns=[c[0] for c in columns], show='headings', height=5)
        for column, title, width in columns:
            table.heading(column, text=tr(title), anchor='w')
            table.column(column, width=width, stretch=column in ('host','detail'))
        horizontal = ttk.Scrollbar(preview_frame, orient='horizontal', command=table.xview)
        vertical = ttk.Scrollbar(preview_frame, command=table.yview)
        table.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        table.tag_configure('row_error', foreground=palette(self).danger)
        horizontal.pack(side='bottom', fill='x')
        vertical.pack(side='right', fill='y')
        table.pack(fill='both', expand=True)

        def recognize():
            rows = [(tr('Вставка'), row) for row in preview_proxy_text(raw.get('1.0','end-1c'), scheme.get(), tags.get())]
            for source in sources:
                rows.extend((source.name, row) for row in source.preview(scheme.get(), tags.get()))
                if len(rows) > MAX_IMPORT_ROWS:
                    raise ValueError(IMPORT_LIMIT_ERROR)
            ready = [row.item for _, row in rows if row.item is not None]
            errors = len(rows) - len(ready)
            table.delete(*table.get_children())
            for source, row in rows:
                if row.item is None:
                    table.insert('', 'end', values=(source, row.number, '', '', '', '', tr(row.error)), tags=('row_error',))
                else:
                    proxy, _, note, _ = row.item
                    authorisation = '••••••' if proxy.username else tr('Нет')
                    table.insert('', 'end', values=(source, row.number, proxy.scheme, proxy.host, proxy.port, authorisation, note))
            summary = tr('Готово к импорту {count}. Строк с ошибками {errors}.').format(count=len(ready), errors=errors)
            status.set(summary if rows else tr('Вставьте список прокси или выберите файл.'))
            add_button.state(['!disabled' if ready else 'disabled'])
            return ready, errors

        def update_preview():
            try:
                return recognize()
            except ValueError as error:
                table.delete(*table.get_children())
                status.set(tr(str(error)))
                add_button.state(['disabled'])
                return [], 0

        scheduled=None
        def delayed_preview():
            nonlocal scheduled
            scheduled = None
            update_preview()

        def schedule(*_):
            nonlocal scheduled
            if scheduled is not None:w.after_cancel(scheduled)
            scheduled=w.after(180,delayed_preview)
        def modified(_):
            if raw.edit_modified():
                raw.edit_modified(False)
                schedule()
        raw.bind('<<Modified>>',modified,add='+')
        scheme.trace_add('write',schedule)
        tags.trace_add('write',schedule)
        w.bind('<Destroy>',lambda e:w.after_cancel(scheduled) if e.widget is w and scheduled is not None else None,add='+')
        def save():
            parsed, errors = update_preview()
            if not parsed:
                return
            added, skipped = self.library.add(parsed, dedup.get())
            w.destroy()
            self.refresh()
            message = tr('Добавлено прокси: {added}. Пропущено дубликатов: {skipped}.').format(added=added, skipped=skipped)
            if errors:
                message += ' ' + tr('Пропущено строк с ошибками — {count}.').format(count=errors)
            self.app.message.set(message)

        def import_file():
            path = filedialog.askopenfilename(parent=w, filetypes=[
                (tr('Списки прокси'), '*.txt *.csv *.tsv'), ('CSV / TSV', '*.csv *.tsv'), (tr('Текст'), '*.txt')])
            if path:
                source = load_proxy_file(path)
                if not source.preview(scheme.get(), tags.get()):
                    raise ValueError('В файле нет строк с прокси.')
                sources.append(source)
                try:
                    recognize()
                except ValueError:
                    sources.pop()
                    raise

        def clear():
            sources.clear()
            raw.delete('1.0','end')
            update_preview()

        ttk.Button(controls,text=tr('Из TXT / CSV'),command=lambda:self.app.guard(import_file)).pack(side='left',padx=(0,6))
        ttk.Button(controls,text=tr('Вставить'),command=lambda:paste_entry(raw, update_preview)).pack(side='left',padx=(0,6))
        ttk.Button(controls,text=tr('Распознать'),command=update_preview).pack(side='left',padx=(0,6))
        ttk.Button(controls,text=tr('Очистить'),command=clear).pack(side='left')
        ttk.Checkbutton(controls,text=tr('Проверять дубликаты'),variable=dedup).pack(side='left',padx=15)
        add_button = ttk.Button(controls,text=tr('Добавить'),style='Accent.TButton',command=lambda:self.app.guard(save))
        add_button.pack(side='right')
        ttk.Label(body,textvariable=status,foreground=palette(self).muted,wraplength=730).pack(side='bottom',anchor='w',pady=8)
        preview_frame.pack(fill='both',expand=True)
        update_preview()
        w.bind('<Escape>',lambda _:w.destroy())
        return w

    def assign(self):
        row=self.selected(True)[0];proxy=self.credentials(row);profiles=self.app.store.list()
        if not profiles:raise ValueError('Сначала создайте профиль.')
        w=tk.Toplevel(self);w.title(self.app.tr('Назначить прокси профилю'));w.transient(self.app.root)
        center_dialog(w,self.app.root)
        f=ttk.Frame(w,padding=20);f.pack(fill='both',expand=True)
        dialog_heading(f,w.title(),'user-round',proxy_uri(row['endpoint']))
        combo=ttk.Combobox(f,values=[json.loads(p['config'])['name']+' · '+p['id'][:8] for p in profiles],state='readonly');combo.pack(fill='x');combo.current(0)
        from .proxy_settings import assignment_options
        options=assignment_options(f,self.app.life.browser)
        def save():
            self.app.service.assign_proxy(profiles[combo.current()]['id'],proxy,**options())
            w.destroy();self.refresh();self.app.message.set(self.app.tr('Прокси назначен. Новое соединение применяется при запуске профиля.'))
        ttk.Button(f,text=self.app.tr('Назначить'),style='Accent.TButton',command=lambda:self.app.guard(save)).pack(anchor='e',pady=12)
        w.bind('<Escape>',lambda _:w.destroy())
        return w

    def edit(self):
        row=self.selected(True)[0]
        if row['kind']!='Импортирован':return self.app.assign_proxy(row['profiles'][0][0])
        w=tk.Toplevel(self);w.title(self.app.tr('Изменить прокси'))
        w.transient(self.app.root)
        center_dialog(w,self.app.root)
        f=ttk.Frame(w,padding=20);f.pack(fill='both',expand=True)
        dialog_heading(f,w.title(),'wifi')
        tags=tk.StringVar(value=', '.join(row['tags']));note=tk.StringVar(value=row['note'])
        address=tk.StringVar(value=proxy_uri(row['endpoint']).partition('://')[2])
        login=tk.StringVar()
        password=tk.StringVar()
        scheme = tk.StringVar(w, value=row['endpoint']['scheme'])
        ttk.Label(f,text=self.app.tr('Протокол для адреса без схемы')).pack(anchor='w')
        ttk.Combobox(f,textvariable=scheme,state='readonly',values=('http','https','socks4','socks5')).pack(fill='x',pady=(3,8))
        ttk.Label(f,text=self.app.tr('Адрес прокси (изменение не меняет уже назначенные профили)')).pack(anchor='w')
        address_field = ttk.Entry(f,textvariable=address)
        address_field.pack(fill='x',pady=6)
        ttk.Label(f,text=self.app.tr('Новый логин и пароль. Пустые поля сохраняют прежние.')).pack(anchor='w')
        auth=ttk.Frame(f);auth.pack(fill='x')
        ttk.Entry(auth,textvariable=login).pack(side='left',fill='x',expand=True,pady=6)
        ttk.Entry(auth,textvariable=password,show='•').pack(side='left',fill='x',expand=True,padx=(8,0),pady=6)
        clear=tk.BooleanVar();ttk.Checkbutton(f,text=self.app.tr('Убрать авторизацию'),variable=clear).pack(anchor='w')
        ttk.Label(f,text=self.app.tr('Теги через запятую')).pack(anchor='w');ttk.Entry(f,textvariable=tags).pack(fill='x',pady=6)
        ttk.Label(f,text=self.app.tr('Заметка')).pack(anchor='w');ttk.Entry(f,textvariable=note).pack(fill='x',pady=6)
        def fill_address():
            try:
                incoming = parse_proxy(address.get(),scheme.get())
            except ValueError:
                return
            scheme.set(incoming.scheme)
            address.set(proxy_uri(incoming.public()).partition('://')[2])
            login.set(incoming.username)
            password.set(incoming.password)
            if incoming.username:
                clear.set(False)
        install_entry_editing(address_field, on_paste=fill_address)
        def save():
            old=self.library.credentials(row['id'])
            user,secret=(('','') if clear.get() else (login.get(),password.get()) if login.get() or password.get() else (old.username,old.password))
            proxy=parse_proxy(address.get(),scheme.get(),username=user,password=secret)
            if (old.username and proxy.public()!=old.public() and not clear.get()
                    and not (login.get() or password.get())):
                raise ValueError(self.app.tr('Для нового адреса введите учётные данные или выберите «Убрать авторизацию».'))
            labels=parse_import('localhost:8080',tags=tags.get())[0][1]
            if len(note.get())>2000:raise ValueError('Заметка — до 2000 символов.')
            rotation=self.library.rotation_url(row['id'])
            self.library.replace(row['id'],(proxy,labels,note.get(),rotation),expected_revision=row['revision'])
            password.set('');w.destroy();self.refresh()
        buttons = ttk.Frame(f)
        buttons.pack(fill='x',pady=10)
        ttk.Button(buttons,text=self.app.tr('Сохранить'),style='Accent.TButton',
                   command=lambda:self.app.guard(save)).pack(side='right')
        ttk.Button(buttons,text=self.app.tr('Отмена'),command=w.destroy).pack(side='right',padx=(0,8))
        w.bind('<Escape>',lambda _:w.destroy())

    def remove(self):
        rows=self.selected()
        if any(r['kind']!='Импортирован' for r in rows):raise ValueError('Прокси из профиля изменяется в настройках профиля.')
        self.undo=[r['id'] for r in rows];self.library.remove(self.undo);self.refresh()
        self.app.message.set(self.app.tr('Прокси удалены из списка. Настройки связанных профилей сохранены.'))

    def restore(self):
        if not self.undo:
            return
        self.library.restore(self.undo);self.undo=[];self.refresh()
        self.app.message.set(self.app.tr('Прокси восстановлены.'))

    def export(self):
        rows=self.selected()
        path=filedialog.asksaveasfilename(parent=self,defaultextension='.json',filetypes=[('JSON','*.json')])
        if path:
            from pathlib import Path
            from .archives import atomic_write
            atomic_write(Path(path),json.dumps([dict(proxy=proxy_uri(r['endpoint']),tags=r['tags'],note=r['note']) for r in rows],ensure_ascii=False,indent=2).encode('utf-8'))
            self.app.message.set(self.app.tr('Экспортированы адреса, теги и заметки. Пароли и ссылки смены IP не экспортируются.'))

    def details(self):
        from .proxy_ui import report_text
        row=self.selected(True)[0]
        tr=self.app.tr
        details = report_text(row['result'],tr) if row['result'] else tr('Прокси ещё не проверен.')
        names = '\n'.join(name for _,name in row['profiles']) or '—'
        messagebox.showinfo(tr('Результат проверки'),
            f"{proxy_uri(row['endpoint'])}\n\n{details}\n\n{tr('Профили')}\n{names}",parent=self)

    def menu(self,event):
        if event.type==tk.EventType.ButtonPress:
            uid=self.table.identify_row(event.y)
            if not uid:return 'break'
            if uid not in self.table.selection():self.table.selection_set(uid)
            x,y=event.x_root,event.y_root
        else:
            selected=self.table.selection()
            if not selected:return 'break'
            self.table.see(selected[0])
            box=self.table.bbox(selected[0],'address')
            if not box:return 'break'
            x,y=self.table.winfo_rootx()+box[0],self.table.winfo_rooty()+box[1]+box[3]
        self.selection()
        for i,button in enumerate((self.check_button,self.assign_button,self.edit_button)):
            self.context.entryconfigure(i,state='disabled' if button.instate(['disabled']) else 'normal')
        self.context.entryconfigure(3,state=self.extras.entrycget(0,'state'))
        self.context.entryconfigure(4,state=self.extras.entrycget(2,'state'))
        self.context.tk_popup(x,y)
        return 'break'

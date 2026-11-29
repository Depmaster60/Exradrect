import json
from datetime import datetime, timedelta
from pathlib import Path
import socket
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from .appearance import palette
from . import __version__
from .model import DEFAULT, proxy_uri
from .archives import backup, restore, atomic_write
from .service import Profiles
from .ui_components import center_dialog, dialog_heading

STATES = {'stopped':'Остановлен', 'starting':'Запускается', 'running':'Работает',
          'stopping':'Останавливается', 'saving':'Сохраняется', 'recovery':'Требуется восстановление',
          'error':'Ошибка', 'syncing':'Синхронизируется', 'purging':'Удаление не завершено'}


HISTORY_EVENTS = {
    'created': ('Профиль создан', 'Профиль'),
    'configuration_updated': ('Настройки изменены', 'Настройки'),
    'configuration_restored': ('Предыдущие настройки восстановлены', 'Настройки'),
    'launch_requested': ('Запрошен запуск', 'Запуски'),
    'close_requested': ('Запрошено закрытие', 'Запуски'),
    'backup_verified': ('Копия проверена', 'Копии'),
    'backup_restored': ('Копия восстановлена', 'Копии'),
    'trashed': ('Перемещён в корзину', 'Профиль'),
    'untrashed': ('Восстановлен из корзины', 'Профиль'),
    'recovery_acknowledged': ('Восстановление подтверждено', 'Профиль'),
}


def _read_profile_events(root, pid):
    events = []
    for suffix in ('.3', '.2', '.1', ''):
        path = root/('events.jsonl'+suffix)
        try:
            with path.open(encoding='utf-8',errors='replace') as stream:
                for line in stream:
                    try:
                        event = json.loads(line)
                        if event['profile'] != pid:
                            continue
                        moment = event['time']
                        stamp = datetime.fromtimestamp(moment).strftime('%d.%m.%Y %H:%M:%S')
                        label, group = HISTORY_EVENTS.get(event['event'], ('Другое событие', 'Профиль'))
                        events.append((moment,stamp,label,group))
                    except (ValueError, KeyError, TypeError, OSError, OverflowError):
                        continue
        except FileNotFoundError:
            continue
    return sorted(reversed(events), key=lambda item:item[0], reverse=True)


class App:
    def __init__(self, root, store, life, diagnostic_url):
        self.root, self.store, self.life = root, store, life
        self.service = Profiles(store, life); self.diagnostic_url = diagnostic_url
        self.trash_mode = False; self.query = tk.StringVar(); self.message = tk.StringVar(value='Локальное хранение • облако отключено')
        root.title('Extrad • пространства браузера'); root.geometry('1180x730'); root.minsize(940,560)
        root.configure(bg='#111827')
        style = ttk.Style(); style.theme_use('clam')
        style.configure('.', background='#111827', foreground='#e5edf7', font=('Segoe UI',10))
        style.configure('TButton', padding=(12,8), background='#263449')
        style.map('TButton', background=[('active','#36536b')])
        style.configure('TEntry', fieldbackground='#1e293b', insertcolor='white')
        style.configure('Treeview', background='#182235', fieldbackground='#182235', foreground='#e5edf7', rowheight=36)
        style.configure('Treeview.Heading', background='#263449', padding=9)
        style.map('Treeview', background=[('selected','#286d68')])
        header=ttk.Frame(root,padding=20); header.pack(fill='x')
        ttk.Label(header,text='EXTRAD',font=('Segoe UI',24,'bold'),foreground='#80d5be').pack(side='left')
        ttk.Label(header,text='   Изолированные рабочие пространства',font=('Segoe UI',12)).pack(side='left')
        ttk.Label(header,text='0.1 / LOCAL',foreground='#a8b8cb').pack(side='right')
        nav=ttk.Frame(root,padding=(20,0)); nav.pack(fill='x')
        for label,command in [('Профили',lambda:self.mode(False)),('Корзина',lambda:self.mode(True)),
                              ('Диагностика',self.diagnostics),('Проверить прокси',self.probe_proxy),('Настройки',self.settings),('Справка',self.help)]:
            ttk.Button(nav,text=label,command=lambda c=command:self.guard(c)).pack(side='left',padx=(0,8))
        toolbar=ttk.Frame(root,padding=20); toolbar.pack(fill='x')
        ttk.Button(toolbar,text='+ Создать',command=lambda:self.guard(self.editor)).pack(side='left')
        ttk.Button(toolbar,text='Импорт JSON',command=lambda:self.guard(self.import_config)).pack(side='left',padx=8)
        ttk.Button(toolbar,text='Восстановить копию',command=lambda:self.guard(self.restore_backup)).pack(side='left')
        ttk.Entry(toolbar,textvariable=self.query,width=30).pack(side='right')
        ttk.Label(toolbar,text='Поиск:  ').pack(side='right'); self.query.trace_add('write',lambda *_:self.refresh())
        self.table=ttk.Treeview(root,columns=('name','state','tags','folder','proxy','saved'),show='headings',selectmode='extended')
        for column,title,width in [('name','Название',220),('state','Процесс',185),('tags','Теги / метка',150),
                                  ('folder','Папка',100),('proxy','Маршрут',170),('saved','Сохранение',180)]:
            self.table.heading(column,text=title,command=lambda c=column:self.sort(c));self.table.column(column,width=width)
        self.table.pack(fill='both',expand=True,padx=20)
        actions=ttk.Frame(root,padding=20);actions.pack(fill='x')
        for index,(label,fn) in enumerate([('Запустить',self.launch),('Закрыть',self.stop),('Изменить',lambda:self.editor(self.selected()[0])),
                         ('Дублировать',self.duplicate),('Экспорт',self.export_config),('Резервная копия',self.backup),
                         ('Корзина ↔',self.trash),('Восстановление',self.recover),('История',self.history)]):
            ttk.Button(actions,text=label,command=lambda c=fn:self.guard(c)).grid(row=index//5,column=index%5,sticky='ew',padx=(0,8),pady=4)
        for index in range(5):actions.columnconfigure(index,weight=1)
        ttk.Label(root,textvariable=self.message,padding=(20,0,20,15),foreground='#a8b8cb').pack(fill='x')
        root.bind('<Control-n>',lambda _:self.guard(self.editor)); root.bind('<F5>',lambda _:self.guard(self.poll))
        root.protocol('WM_DELETE_WINDOW',self.quit)
        self.refresh(); self._poll_after=root.after(300,self.poll)

    def guard(self, fn):
        try:
            result=fn(); self.refresh(); return result
        except Exception as e:
            tr=getattr(self,'tr',str)
            if hasattr(self,'manager'):
                from .ui_sound import play
                play(self.manager.options,'error')
            messagebox.showerror(tr('Операция не выполнена'),tr(str(e)),parent=self.root)

    def selected(self):
        ids=list(self.table.selection())
        if not ids: raise ValueError('Выберите профиль в таблице.')
        return ids

    def refresh(self):
        selected=self.table.selection(); self.table.delete(*self.table.get_children())
        for p in self.store.list(self.trash_mode):
            c=json.loads(p['config'])
            if self.query.get().casefold() not in ' '.join([c['name'],c['folder'],c['label'],*c['tags']]).casefold(): continue
            saved='Сохранено локально' if p['clean'] else 'Не подтверждено'
            self.table.insert('', 'end', iid=p['id'], values=(c['name'],STATES[p['state']],
                ', '.join(c['tags'])+' / '+c['label'],c['folder'],proxy_uri(c['proxy']) if c['proxy'] else 'Прямое',saved))
        for pid in selected:
            if self.table.exists(pid): self.table.selection_add(pid)

    def mode(self, trash):
        self.trash_mode=trash; self.message.set('Корзина: хранение без срока, автоматического удаления нет.' if trash else 'Локальное хранение • облако отсутствует'); self.refresh()

    def sort(self, column):
        for index,(_,iid) in enumerate(sorted((self.table.set(i,column),i) for i in self.table.get_children())):
            self.table.move(iid,'',index)

    def poll(self):
        previous=getattr(self,'_poll_after',None)
        if previous:
            self.root.after_cancel(previous)
        self._poll_after=None
        try:
            self.life.reconcile(); self.refresh()
        except Exception:
            self.message.set('Проверка процессов недоступна. Запуск и операции с данными заблокированы.')
        else:
            if hasattr(self,'manager'):
                try:self.manager.tick()
                except Exception as error:self.message.set(str(error))
        self._poll_after=self.root.after(5000,self.poll)

    def editor(self, pid=None):
        if pid: self.life.idle(pid)
        cfg=json.loads(self.store.get(pid)['config']) if pid else json.loads(json.dumps(DEFAULT))
        if not pid and hasattr(self,'folder') and self.folder.get()!='Все папки':
            cfg['folder']=self.folder.get()
        window=tk.Toplevel(self.root)
        window.transient(self.root)
        window.configure(bg=palette(self.root).surface)
        window.minsize(490,440)
        window.geometry('590x490')
        form=ttk.Frame(window,padding=(22,18));form.pack(fill='both',expand=True)
        tr=getattr(self,'tr',str)
        window.title(tr('Настройки профиля'))
        dialog_heading(form,tr('Изменить профиль' if pid else 'Создать профиль'),'user-round',
                       cfg['name'] if pid else None)
        center_dialog(window,self.root)
        buttons = ttk.Frame(form)
        buttons.pack(side='bottom',fill='x',pady=(12,0))
        ttk.Separator(form,style='Rule.TSeparator').pack(side='bottom',fill='x',pady=(12,0))
        book=ttk.Notebook(form);book.pack(fill='both',expand=True)
        general=ttk.Frame(book,padding=16)
        connection=ttk.Frame(book,padding=16)
        book.add(general,text=tr('Профиль'));book.add(connection,text=tr('Подключение'))
        fields={}
        for section in (general,connection):
            section.columnconfigure((0,1),weight=1,uniform='field')
        for key,label,value in [('name','Название',cfg['name']),('description','Описание',cfg['description']),
            ('tags','Теги через запятую',', '.join(cfg['tags'])),('folder','Папка (метка)',cfg['folder']),
            ('label','Пользовательский статус (метка)',cfg['label']),('start_pages','Стартовые URL через пробел',' '.join(cfg['start_pages'])),
            ('proxy','Адрес прокси',proxy_uri(cfg['proxy']) if cfg['proxy'] else '')]:
            section=connection if key in ('proxy','start_pages') else general
            row,col,span = {'name':(0,0,2),'description':(1,0,2),'tags':(2,0,1),'folder':(2,1,1),
                            'label':(3,0,2),'start_pages':(0,0,2),'proxy':(1,0,2)}[key]
            cell = ttk.Frame(section)
            cell.grid(row=row,column=col,columnspan=span,sticky='ew',padx=(0,8) if key=='tags' else 0,pady=(0,8))
            ttk.Label(cell,text=tr(label)).pack(anchor='w',pady=(0,2))
            v=tk.StringVar(value=value)
            fields[key]=v
            if key == 'folder' and hasattr(self, '_folder_names'):
                entry = ttk.Combobox(cell,textvariable=v,values=['', *self._folder_names])
            else:
                entry = ttk.Entry(cell,textvariable=v,show='•' if key=='proxy' else '')
            entry.pack(fill='x')
            if key=='name':
                window.after_idle(entry.focus_set)
            if key == 'proxy':
                from .entry_edit import install_entry_editing
                install_entry_editing(entry)
                show = tk.BooleanVar(window)
                ttk.Checkbutton(cell,text=tr('Показать строку прокси'),variable=show,
                                command=lambda field=entry:field.configure(show='' if show.get() else '•')).pack(anchor='w',pady=(4,0))
        options=ttk.Frame(connection)
        options.grid(row=2,column=0,columnspan=2,sticky='ew')
        library_rows=[]
        if not pid:
            from .proxy_library import ProxyLibrary
            library=ProxyLibrary(self.store)
            library_rows=library.rows()
            if library_rows:
                ttk.Label(options,text=tr('Источник прокси')).pack(anchor='w')
                source=ttk.Combobox(options,state='readonly',values=[tr('Ввести адрес вручную'),
                      *(f"{r['id']} · {proxy_uri(r['endpoint'])}" for r in library_rows)])
                source.current(0);source.pack(fill='x')
                source.bind('<<ComboboxSelected>>',lambda _:entry.state(['disabled' if source.current()>0 else '!disabled']))
        if not pid:
            native_environment = tk.BooleanVar(master=window, value=False)
            ttk.Checkbutton(options, text=tr('Штатная среда Chromium'), variable=native_environment).pack(anchor='w')
        ttk.Label(options,text=tr('Пустой адрес включает прямое соединение. Для адреса без протокола используется HTTP.'),style='Muted.TLabel',wraplength=420).pack(anchor='w',pady=6)
        ttk.Button(options,text=tr('Логин и пароль прокси…'),state='normal' if pid else 'disabled',
                   command=lambda:self.guard(lambda:self.assign_proxy(pid))).pack(anchor='w',pady=4)
        sites=ttk.Frame(book,padding=16);book.add(sites,text=tr('DNS и сайты'))
        ttk.Label(sites,text=tr('DNS-сервер профиля')).pack(anchor='w')
        dns=tk.StringVar(window,cfg.get('dns_server',''))
        ttk.Combobox(sites,textvariable=dns,values=('', 'https://dns.google/dns-query','https://cloudflare-dns.com/dns-query')).pack(fill='x',pady=(3,4))
        ttk.Label(sites,text=tr('Пустое поле использует настройку DNS менеджера. Доступны DNS через HTTPS, TLS и TCP по маршруту профиля.'),
                  style='Muted.TLabel',wraplength=400).pack(anchor='w',pady=(0,10))
        ttk.Label(sites,text=tr('Дополнительно блокировать домены профиля')).pack(anchor='w')
        blocked=tk.Text(sites,height=4,width=35,relief='solid',borderwidth=1)
        blocked.pack(fill='both',expand=True,pady=4);blocked.insert('1.0','\n'.join(cfg.get('blocked_domains',())))
        def save():
            from .proxy_check import parse_proxy
            c=dict(cfg)
            for k in ('name','description','folder','label'): c[k]=fields[k].get()
            c['tags']=[t.strip() for t in fields['tags'].get().split(',') if t.strip()]
            c['dns_server']=dns.get().strip()
            c['blocked_domains']=[v.strip() for v in blocked.get('1.0','end').splitlines() if v.strip()]
            for key in ('dns_server','blocked_domains'):
                if key not in cfg and not c[key]:c.pop(key)
            c['start_pages']=fields['start_pages'].get().split();raw=fields['proxy'].get().strip()
            if library_rows and source.current()>0:
                proxy=library.credentials(library_rows[source.current()-1]['id'])
                c['proxy']=proxy.public()
                raw=proxy_uri(c['proxy'])
            elif raw:
                proxy=parse_proxy(raw)
                if pid and proxy.username:raise ValueError(tr('Для изменения пароля используйте «Логин и пароль прокси…».'))
                if not (c['proxy'] and c['proxy']['auth']=='managed' and proxy_uri(c['proxy'])==proxy_uri(proxy.public())):
                    c['proxy']=proxy.public()
            else:c['proxy']=None
            if pid:
                self.service.edit_draft(pid,cfg,c)
            else:
                from .proxy_settings import new_environment
                c['environment'] = {} if native_environment.get() else new_environment(browser=self.life.browser, randomize=True)
                if raw and proxy.username:
                    created=self.service.create_authenticated(c,proxy)
                else:
                    created, = self.store.create_many([c])
                window.destroy()
                self.mode(False)
                if not self.table.exists(created):
                    self.query.set('')
                    if hasattr(self,'folder') and self.folder.get()!='Все папки':
                        self.folder.set(c['folder'] or 'Все папки')
                    if hasattr(self,'state'):
                        self.state.set(tr('Все состояния'))
                self.table.selection_set(created)
                self.table.focus(created)
                self.table.see(created)
                self.message.set('Профиль создан: '+c['name'])
                return
            window.destroy()
        ttk.Button(buttons,text=tr('Сохранить'),style='Accent.TButton',command=lambda:self.guard(save)).pack(side='right')
        ttk.Button(buttons,text=tr('Отмена'),command=window.destroy).pack(side='right',padx=(0,8))
        window.bind('<Escape>',lambda _:window.destroy())
        return window

    def launch(self):
        for pid in self.selected(): self.life.start(pid)

    def stop(self):
        for pid in self.selected(): self.life.stop(pid)
        self.message.set('Отправлен запрос закрытия. Ожидаем завершения процессов; данные пока заняты.')

    def duplicate(self):
        for pid in self.selected(): self.service.duplicate(pid)

    def trash(self):
        for pid in self.selected(): self.service.trash(pid,restore=self.trash_mode)

    def recover(self):
        ids=self.selected()
        if messagebox.askyesno('Восстановление','Последнее сохранение могло быть прервано. Рекомендуется сначала сделать резервную копию.\nРазрешить запуск с восстановлением средствами Chromium?'):
            for pid in ids:self.life.recover(pid)

    def export_config(self):
        ids=self.selected()
        if not messagebox.askyesno('Состав экспорта','Экспорт: названия, описания, теги, папки, адреса прокси и стартовых страниц.\nCookies, пароли и данные сайтов не включаются. Query и fragment стартовых URL удаляются. Продолжить?'):return
        path=filedialog.asksaveasfilename(defaultextension='.json',initialfile='exradrect-config.json')
        if path:self.service.export(ids,path)

    def import_config(self):
        path=filedialog.askopenfilename(filetypes=[('Extrad JSON','*.json')])
        if not path:return
        configs=self.service.preview_import(path)
        self.preview('Предпросмотр импорта',json.dumps(configs,ensure_ascii=False,indent=2),
                     lambda:self.store.create_many(configs),'Создать все профили')

    def backup(self):
        pid=self.selected()[0]
        if not messagebox.askyesno('Защищённая копия','Копия включает данные сайтов, cookies, токены и пароль назначенного прокси. Шифрование DPAPI привязывает файл к текущей учётной записи Windows.\nЛимит: 127 МиБ. Создать?'):return
        import datetime
        stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        path=filedialog.asksaveasfilename(defaultextension='.exradrect',initialdir=self.store.root/'backups',initialfile=pid+'-'+stamp+'.exradrect')
        if path:backup(self.store,self.life,pid,path);self.message.set('Копия зашифрована и проверена тестовым восстановлением.')

    def restore_backup(self):
        path=filedialog.askopenfilename(filetypes=[('Копия Extrad','*.exradrect')])
        if path:
            pid = restore(self.store,self.life,path)
            proxy = json.loads(self.store.get(pid)['config'])['proxy']
            message = 'Восстановлен новый профиль. Подтвердите восстановление перед запуском.'
            if proxy and proxy['auth'] == 'managed':
                from .proxy_vault import load_proxy
                try:
                    load_proxy(self.store, pid, proxy)
                except ValueError:
                    message += ' В копии нет доступного пароля прокси. Назначьте прокси заново.'
            self.message.set(message)

    def preview(self,title,text,action=None,label='Применить'):
        tr=getattr(self,'tr',str)
        w=tk.Toplevel(self.root);w.title(tr(title));w.geometry('760x500')
        w.transient(self.root)
        center_dialog(w,self.root)
        frame=ttk.Frame(w,padding=20);frame.pack(fill='both',expand=True)
        dialog_heading(frame,tr(title),'info')
        footer=ttk.Frame(frame);footer.pack(side='bottom',fill='x',pady=(12,0))
        p=palette(self.root)
        t=tk.Text(frame,bg=p.panel,fg=p.ink,insertbackground=p.ink,wrap='word',relief='flat',
                  borderwidth=0,padx=12,pady=12,font=('Segoe UI',10))
        t.pack(fill='both',expand=True);t.insert('1.0',text);t.configure(state='disabled')
        if action:
            def apply():action();w.destroy()
            ttk.Button(footer,text=tr(label),style='Accent.TButton',command=lambda:self.guard(apply)).pack(side='right')
        ttk.Button(footer,text=tr('Закрыть'),command=w.destroy).pack(side='right',padx=(0,8 if action else 0))
        w.bind('<Escape>',lambda _:w.destroy())
        return w

    def history(self):
        import difflib
        ids = self.selected()
        if len(ids) != 1:
            raise ValueError('Выберите один профиль для просмотра истории.')
        pid = ids[0]
        w = tk.Toplevel(self.root)
        w.title('История профиля')
        w.geometry('740x480')
        w.minsize(660,390)
        panel = ttk.Frame(w,padding=16)
        panel.pack(fill='both',expand=True)
        panel.columnconfigure(0,weight=1)
        panel.rowconfigure(3,weight=1)
        title = ttk.Label(panel,font=('Segoe UI',16,'bold'))
        title.grid(row=0,column=0,sticky='ew')
        tools = ttk.Frame(panel)
        tools.grid(row=1,column=0,sticky='ew',pady=(12,8))
        periods = {'Весь журнал':None,'За сутки':1,'За неделю':7,'За 30 дней':30,'Свой период':None}
        period = tk.StringVar(w,value='Весь журнал')
        group = tk.StringVar(w,value='Все события')
        groups = ['Все события','Запуски','Настройки','Копии','Профиль']
        table_area = ttk.Frame(panel)
        table_area.grid(row=3,column=0,sticky='nsew')
        dates = ttk.Frame(panel)
        today = datetime.now().date()
        date_from = tk.StringVar(w,value=(today-timedelta(days=6)).strftime('%d.%m.%Y'))
        date_to = tk.StringVar(w,value=today.strftime('%d.%m.%Y'))
        for label, variable in [('С',date_from),('По',date_to)]:
            ttk.Label(dates,text=label).pack(side='left',padx=(0,4))
            field = ttk.Entry(dates,textvariable=variable,width=12)
            field.pack(side='left',padx=(0,10))
            field.bind('<Return>',lambda _:show_events())
        ttk.Button(dates,text='Применить период',command=lambda:show_events()).pack(side='left')
        table = ttk.Treeview(table_area,columns=('time','event'),show='headings')
        for key,label,width in [('time','Дата и время',170),('event','Событие',350)]:
            table.heading(key,text=label,anchor='w')
            table.column(key,width=width)
        scroll = ttk.Scrollbar(table_area,command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        table.pack(fill='both',expand=True)
        info = ttk.Label(panel,foreground=palette(self.root).muted)
        info.grid(row=4,column=0,sticky='w',pady=(6,10))
        events = []
        versions = []

        def show_events(*_):
            days = periods[period.get()]
            cutoff = datetime.now().timestamp()-days*86400 if days else float('-inf')
            table.delete(*table.get_children())
            custom = period.get()=='Свой период'
            if custom:
                dates.grid(row=2,column=0,sticky='ew',pady=(0,8))
                try:
                    first = datetime.strptime(date_from.get().strip(),'%d.%m.%Y').date()
                    last = datetime.strptime(date_to.get().strip(),'%d.%m.%Y').date()
                except ValueError:
                    info.configure(text='Введите обе даты в формате ДД.ММ.ГГГГ.')
                    return
                if first > last:
                    info.configure(text='Дата окончания должна совпадать с датой начала или быть позднее.')
                    return
            else:
                dates.grid_remove()
            visible = [(stamp,label) for moment,stamp,label,kind in events
                       if moment>=cutoff and group.get() in ('Все события',kind)
                       and (not custom or first<=datetime.fromtimestamp(moment).date()<=last)]
            for values in visible:
                table.insert('','end',values=values)
            info.configure(text=f'Событий: {len(visible)}' if visible else
                           'По выбранным фильтрам событий нет.' if events else 'В локальном журнале пока нет записей.')

        def refresh():
            profile = self.store.get(pid)
            latest = self.store.db.execute('SELECT revision,config FROM history WHERE profile_id=? '
                                           'ORDER BY revision DESC LIMIT 2',(pid,)).fetchall()
            loaded = _read_profile_events(self.store.root,pid)
            events[:] = loaded
            versions[:] = latest
            title.configure(text=json.loads(profile['config'])['name'])
            restore.configure(state='normal' if len(latest)==2 and profile['trashed'] is None
                              and profile['state']=='stopped' else 'disabled')
            details.configure(state='normal' if latest else 'disabled')
            show_events()

        def changes():
            current = json.dumps(json.loads(versions[0]['config']),ensure_ascii=False,indent=2)
            text = 'Текущая версия '+str(versions[0]['revision'])+'\n'+current
            if len(versions)>1:
                previous = json.dumps(json.loads(versions[1]['config']),ensure_ascii=False,indent=2)
                text += '\n\nИзменения\n'+''.join(difflib.unified_diff(
                    previous.splitlines(True),current.splitlines(True),fromfile='Предыдущая',tofile='Текущая'))
            self.preview('История конфигурации',text)

        def restore_revision():
            self.service.restore_previous_config(pid,versions[0]['revision'])
            self.message.set('Предыдущие настройки профиля восстановлены.')
            w.destroy()

        for variable,values in [(period,list(periods)),(group,groups)]:
            item = ttk.Combobox(tools,textvariable=variable,values=values,state='readonly',width=16)
            item.pack(side='left',padx=(0,8))
            item.bind('<<ComboboxSelected>>',show_events)
        ttk.Button(tools,text='Обновить',command=lambda:self.guard(refresh)).pack(side='right')
        buttons = ttk.Frame(panel)
        buttons.grid(row=5,column=0,sticky='ew')
        details = ttk.Button(buttons,text='Изменения настроек',command=lambda:self.guard(changes))
        details.pack(side='left')
        restore = ttk.Button(buttons,text='Восстановить предыдущую конфигурацию',
                             command=lambda:self.guard(restore_revision))
        restore.pack(side='left',padx=6)
        try:
            refresh()
        except Exception:
            w.destroy()
            raise
        w.bind('<Escape>',lambda _:w.destroy())
        return w

    def settings(self):
        path=filedialog.askopenfilename(title='Ядро для всех будущих запусков: chrome.exe или msedge.exe',filetypes=[('Браузер','*.exe')])
        if path:
            if Path(path).name.lower() not in ('chrome.exe','msedge.exe'):raise ValueError('Выберите chrome.exe или msedge.exe.')
            if not Path(path).is_file():raise ValueError('Выбранный файл браузера не найден.')
            atomic_write(self.store.root/'settings.json',json.dumps({'browser':path}).encode())
            self.life.browser=path

    def diagnostics(self):
        import platform
        from .platform_win import file_version
        exists=bool(self.life.browser) and Path(self.life.browser).is_file()
        report={'app':__version__,'python':platform.python_version(),'database':self.store.db.execute('PRAGMA integrity_check').fetchone()[0],
                'core_sha256':self.life.browser_identity() if exists else None,'core_file':Path(self.life.browser).name if exists else None,
                'core_version':file_version(self.life.browser) if exists else 'not_selected',
                'profiles':len(self.store.list()),'trash':len(self.store.list(True)),
                'environment':'per-profile native or experimental page emulation',
                'experimental_profiles':sum(bool(json.loads(p['config'])['environment']) for p in self.store.list()),
                'fingerprint_coverage':'page/iframe only; worker and service-worker consistency not verified',
                'proxy_auth':'HTTP, HTTPS, SOCKS4 user ID and SOCKS5; credentials stored with Windows DPAPI','sync':'configuration preview only',
                'domain_history':{'enabled':self.manager.options.record_sites if hasattr(self,'manager') else False,
                                  'scope':'profile TCP domain and byte counts via the manager relay'},
                'diagnostic_page':self.diagnostic_url}
        text=json.dumps(report,ensure_ascii=False,indent=2)+'\n\nОткройте адрес тестовой страницы в окне нужного профиля. При обязательном прокси loopback тоже проходит через прокси; исключения автоматически не добавляются.'
        def export_report():
            path=filedialog.asksaveasfilename(defaultextension='.json',initialfile='exradrect-diagnostics.json')
            if path:atomic_write(path,json.dumps(report,ensure_ascii=False,indent=2).encode())
        self.preview('Диагностика: предпросмотр отчёта',text,export_report,'Экспорт этого отчёта')

    def probe_proxy(self):
        from .network import probe
        pid=self.selected()[0];proxy=json.loads(self.store.get(pid)['config'])['proxy']
        result=probe(proxy)
        self.preview('Проверка доступности прокси',json.dumps(result,ensure_ascii=False,indent=2)+
                     '\n\nПроверяется только TCP и, для HTTPS, сертификат TLS. Авторизация, внешний IP и маршрут браузера не проверяются. Это не гарантия качества адреса.')

    def help(self):
        self.preview('Extrad — справка',
            'Профили. Нажмите «Создать профиль», задайте имя и сохраните. Выберите строку и нажмите «Запустить». Для работы без дополнительных настроек среды при создании доступен флажок «Штатная среда Chromium».\n\n'
            'Папки. Выберите папку слева, чтобы увидеть её профили. Поиск над таблицей ищет по названию, заметкам, тегам и адресу прокси.\n\n'
            'История. Откройте меню строки правой кнопкой мыши или сочетанием Shift+F10 и выберите «История». В журнале можно задать период.\n\n'
            'Прокси. В разделе «Прокси» добавьте адрес, затем выберите «Назначить профилю». Для HTTP, HTTPS и SOCKS5 с авторизацией оставьте менеджер открытым до закрытия профиля.\n\n'
            'Сохранение. Нажмите «Закрыть» и дождитесь состояния «Остановлен». В меню «Ещё» доступна резервная копия с данными сайтов. Восстановить её можно через «Копии» в той же учётной записи Windows с совместимым ядром.\n\n'
            'Удаление. Сначала профиль перемещается в корзину. Чтобы вернуть его, выберите «Восстановить». Окончательное удаление требует отдельного подтверждения.\n\n'
            'Оформление. В «Настройках» доступны тема, цвет и плотность таблицы. Ctrl+N создаёт профиль, Ctrl+F открывает поиск, F5 обновляет список.')

    def quit(self):
        if hasattr(self,'manager') and self.manager.request_quit():return
        controllers=getattr(self.life,'controllers',{})
        relays=getattr(self.life,'relays',{})
        if any(c.process.poll() is None for c in controllers.values()) or relays:
            messagebox.showinfo('Работающие профили','Сначала закройте профили с эмуляцией или авторизованным прокси. Их работу поддерживает менеджер.',parent=self.root)
            return
        if any(p['state'] in ('running','starting','stopping') for p in self.store.list()):
            if not messagebox.askyesno('Закрытие менеджера','Браузеры продолжат работать. Следующий запуск заново проверит процессы; неподтверждённое сохранение потребует восстановления. Закрыть менеджер?'):return
        self.root.destroy()

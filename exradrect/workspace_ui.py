"""Desktop workspace for browser profiles."""
import json
import time
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
from .ui import STATES
from .service import Profiles
from .templates import Templates
from .model import proxy_uri

from .appearance import Appearance, DARK, LIGHT, apply_theme, palette
from .brand import load_icons
from .table_controls import managed_table


FOLDER_COLORS = {
    'Ирис': ('#996ae0','#7042ac','#c9a7ff'),
    'Океан': ('#298eab','#146a83','#80d7ed'),
    'Роза': ('#c16192','#934269','#f4abce'),
    'Мята': ('#378e72','#236f55','#87dfbb'),
}
FOLDER_ICONS = ('◇','★','▣','◎','✦')


class WorkspaceShell:
    def __init__(self, root, store, life, diagnostic_url):
        self.root, self.store, self.life = root, store, life
        self.service = Profiles(store, life)
        self.templates = Templates(store)
        self.diagnostic_url = diagnostic_url
        self.trash_mode = False
        self.page = 'profiles'
        self.directories = {}
        self.query = tk.StringVar()
        self.folder = tk.StringVar(value='Все папки')
        self.folder_query = tk.StringVar()
        self.state = tk.StringVar(value='Все состояния')
        self.message = tk.StringVar(value='Готово к работе')
        self.title = tk.StringVar(value='Все профили')
        self.counter = tk.StringVar()
        self.selection_text = tk.StringVar(value='Выберите профили для действий')
        self.sort_column = 'name'; self.sort_reverse = False
        self._folder_names = []; self._folder_labels = []
        self._undo_deleted = []
        self.appearance_path = store.root/'appearance.json'
        self.appearance = Appearance.load(self.appearance_path)
        from .localization import translator
        self.tr = translator(self.appearance.language)
        root.extrad_translate=self.tr
        self.states = {code:self.tr(label) for code,label in STATES.items()}
        self.state.set(self.tr('Все состояния'))
        self.message.set(self.tr('Готово к работе'))
        apply_theme(root, self.appearance)
        self.colors = palette(root)
        root.title(self.tr('Extrad — профили браузера'))
        max_width, max_height = root.maxsize()
        root.geometry(f'{min(1480,max_width)}x{min(850,max_height)}')
        root.minsize(min(1100,max_width),min(680,max_height)); root.configure(bg=self.colors.surface)

        rail = tk.Frame(root, bg=self.colors.nav, width=168)
        rail.pack(side='left', fill='y'); rail.pack_propagate(False)
        logo, self.brand_icon = load_icons(root)
        root.iconphoto(True,logo,self.brand_icon)
        brand = tk.Frame(rail,bg=self.colors.nav)
        brand.pack(fill='x',padx=12,pady=(19,22))
        tk.Label(brand,image=self.brand_icon,bg=self.colors.nav).pack(side='left')
        tk.Label(brand,text='Extrad',bg=self.colors.nav,fg=self.colors.nav_text,
                 font=('Segoe UI',17,'bold')).pack(side='left',padx=6)
        self.nav = {}
        navigation = [
            ('profiles','▤','Профили',lambda:self.mode(False)),
            ('proxies','⇄','Прокси',self.show_proxies),
            ('groups','◇','Группы',lambda:self.show_directory('groups')),
            ('extensions','⊞','Расширения',lambda:self.show_directory('extensions')),
            ('templates','▧','Шаблоны',self.template_window),
            ('backup','▣','Копии',self.backup_window),
            ('trash','♲','Корзина',lambda:self.mode(True)),
            ('team','♧','Команда',self.team_window)]
        for key, icon, label, fn in navigation:
            if key == 'templates':
                tk.Frame(rail, bg=self.colors.nav_active, height=1).pack(fill='x', padx=16, pady=12)
            button = tk.Button(rail, text=icon+'    '+self.tr(label), anchor='w', padx=10, font=('Segoe UI',10), bg=self.colors.nav, fg=self.colors.nav_text,
                relief='flat', bd=0, activebackground=self.colors.nav_active, activeforeground=self.colors.nav_text,
                cursor='hand2', pady=8, command=lambda f=fn:self.guard(f))
            button.pack(fill='x', padx=9, pady=2); self.nav[key] = button
        for text, fn in [('?    Справка',self.help),('⚙    Настройки',self.preferences_window)]:
            tk.Button(rail, text=self.tr(text), anchor='w', padx=16, bg=self.colors.nav, fg=self.colors.nav_text, activebackground=self.colors.nav_active,
                      activeforeground=self.colors.nav_text, relief='flat', bd=0, pady=7, cursor='hand2',
                      command=lambda f=fn:self.guard(f)).pack(side='bottom', fill='x')
        self.sidebar = tk.Frame(root, bg=self.colors.panel, width=188, highlightbackground=self.colors.line, highlightthickness=1)
        self.sidebar.pack(side='left', fill='y'); self.sidebar.pack_propagate(False)
        folder_head = tk.Frame(self.sidebar,bg=self.colors.panel)
        folder_head.pack(fill='x',padx=12,pady=(14,10))
        tk.Label(folder_head, text=self.tr('Папки'), bg=self.colors.panel, fg=self.colors.ink,
                 font=('Segoe UI',16,'bold')).pack(side='left')
        self.folder_more=ttk.Button(folder_head,text=self.tr('⋯'),width=3,command=self._folder_menu)
        self.folder_more.pack(side='right')
        tk.Label(self.sidebar, text=self.tr('Поиск папки'), bg=self.colors.panel, fg=self.colors.muted, font=('Segoe UI',9)).pack(anchor='w', padx=14, pady=(0,4))
        ttk.Entry(self.sidebar, textvariable=self.folder_query).pack(fill='x', padx=12)
        self.folder_list = tk.Listbox(self.sidebar, bg=self.colors.panel, fg=self.colors.ink, selectbackground=self.colors.selected,
            selectforeground=self.colors.accent, bd=0, highlightthickness=0, activestyle='none',
            font=('Segoe UI',10), exportselection=False)
        self.folder_list.pack(fill='both', expand=True, padx=12, pady=(14,0))
        from .workspace_summary import ProfileSummary
        self.summary = ProfileSummary(self.sidebar)
        self.folder_list.bind('<<ListboxSelect>>', self._choose_folder)
        self.folder_list.bind('<Button-3>',self._folder_menu)
        self.folder_list.bind('<F2>',lambda _: self.guard(self.edit_folder))
        self.folder_list.bind('<Delete>',lambda _: self.guard(self.delete_folder))
        self.folder_menu=tk.Menu(root,tearoff=False)
        self.folder_menu.add_command(label=self.tr('Изменить папку'),command=lambda:self.guard(self.edit_folder))
        self.folder_menu.add_command(label=self.tr('Удалить папку'),command=lambda:self.guard(self.delete_folder))
        self.folder_button = ttk.Button(self.sidebar, text=self.tr('+ Создать папку'), command=lambda:self.guard(self.create_folder))
        self.folder_button.pack(fill='x', padx=12, pady=14)
        self._sync_summary()
        self.main = ttk.Frame(root); self.main.pack(side='left', fill='both', expand=True)
        head = ttk.Frame(self.main, padding=(24,20,24,18)); head.pack(fill='x')
        ttk.Label(head, textvariable=self.title, style='PageTitle.TLabel').pack(side='left')
        self.quick_button = ttk.Button(head, text=self.tr('⚡ Быстрый профиль'), command=lambda:self.guard(self.quick_create))
        self.quick_button.pack(side='right')
        self.create_button = ttk.Button(head, text=self.tr('+ Создать профиль'), style='Accent.TButton', command=lambda:self.guard(self.editor))
        self.create_button.pack(side='right', padx=10)
        filters = ttk.Frame(self.main, padding=(22,0,22,14)); filters.pack(fill='x'); self.filters=filters
        ttk.Label(filters, text=self.tr('Поиск'), foreground=self.colors.muted).pack(side='left', padx=(0,8))
        self.search = ttk.Entry(filters, textvariable=self.query, width=28)
        self.search.pack(side='left', fill='x', expand=True)
        self.state_filter = ttk.Combobox(filters, textvariable=self.state, values=[self.tr('Все состояния'),*self.states.values()], state='readonly', width=22)
        self.state_filter.pack(side='left', padx=(10,0))
        ttk.Button(filters, text=self.tr('↻'), width=3, command=lambda:self.guard(self.poll)).pack(side='left', padx=8)
        self.import_button = ttk.Button(filters, text=self.tr('Импорт'), command=lambda:self.guard(self.import_config))
        self.import_button.pack(side='left')
        ttk.Button(filters, text=self.tr('Сбросить'), command=self.reset_filters).pack(side='left', padx=(7,0))
        self.profile_area = ttk.Frame(self.main, padding=(16,0)); self.profile_area.pack(fill='both', expand=True)
        self.table = self._table(self.profile_area, [
            ('check','☐',38),('name','Название',190),('action','',100),('state','Состояние',155),
            ('notes','Заметки',150),('tags','Теги / статус',140),('proxy','Прокси',170)])
        from .table_controls import TableColumns
        self.profile_columns=TableColumns(filters,self.table,store.root/'profile-columns.json',{'name','action','check'})
        self.profile_columns.button(filters).pack(side='left',padx=5)
        self.table.heading('check', command=self.toggle_all)
        self.table.tag_configure('odd', background=self.colors.panel)
        self.table.tag_configure('recovery', foreground=self.colors.warning)
        self.table.bind('<<TreeviewSelect>>', self._selection_changed)
        self.table.bind('<Button-1>', self._checkbox_click)
        self.table.bind('<ButtonRelease-1>', self._row_click)
        self.table.bind('<Double-1>', self._row_edit)
        self.table.bind('<Button-3>', self._context_menu)
        self.table.bind('<Shift-F10>', self._keyboard_menu)
        self.table.bind('<KeyPress-Menu>', self._keyboard_menu)
        self.table.bind('<Delete>',self._delete_key)
        self.table.bind('<Control-a>',self.select_all)
        self.empty_panel = ttk.Frame(self.profile_area, style='Empty.TFrame')
        empty_content = ttk.Frame(self.empty_panel, style='Empty.TFrame')
        empty_content.place(relx=0.5, rely=0.48, anchor='center')
        self.welcome_mark = ttk.Label(empty_content,image=self.brand_icon,background=self.colors.panel)
        self.welcome_mark.pack(pady=(0,10))
        self.empty_title = ttk.Label(empty_content, background=self.colors.panel, font=('Segoe UI',16,'bold'))
        self.empty_title.pack()
        self.empty_detail = ttk.Label(empty_content, background=self.colors.panel, foreground=self.colors.muted, anchor='center', justify='center', wraplength=410)
        self.empty_detail.pack(pady=(4,12))
        self.empty_action = ttk.Button(empty_content, command=lambda: self.guard(self.empty_command))
        self.empty_action.pack()
        self.welcome_actions = ttk.Frame(empty_content,style='Empty.TFrame')
        ttk.Button(self.welcome_actions,text=self.tr('Создать профиль'),style='Accent.TButton',
                   command=lambda:self.guard(self.editor)).pack(side='left',padx=3)
        ttk.Button(self.welcome_actions,text=self.tr('Библиотека прокси'),
                   command=lambda:self.guard(self.show_proxies)).pack(side='left',padx=3)

        self.proxy_area = ttk.Frame(self.main, padding=(16,0))
        self.actions = ttk.Frame(self.main, padding=(20,8)); self.actions.pack(fill='x')
        self.launch_button = ttk.Button(self.actions, text=self.tr('▷ Запустить'), style='Success.TButton', command=lambda:self.guard(self.launch))
        self.launch_button.pack(side='left')
        self.profile_buttons = [self.launch_button]
        for text, fn in [('Закрыть',self.stop),('Изменить',lambda:self.editor(self.selected()[0])),('Теги и папка',self.organize_window)]:
            button=ttk.Button(self.actions, text=self.tr(text), command=lambda f=fn:self.guard(f))
            button.pack(side='left', padx=(7,0)); self.profile_buttons.append(button)
        self.delete_button=ttk.Button(self.actions,text=self.tr('Удалить'),style='Danger.TButton',command=lambda:self.guard(self.trash))
        self.delete_button.pack(side='left',padx=(7,0))
        self.purge_button=ttk.Button(self.actions,text=self.tr('Удалить навсегда'),style='Danger.TButton',
                                    command=lambda:self.guard(self.purge_profile))
        self.fingerprint_button=ttk.Button(self.actions,text=self.tr('Отпечаток'),command=lambda:self.guard(self.fingerprint_window))
        self.fingerprint_button.pack(side='left',padx=(7,0))
        self.more = tk.Menu(root, tearoff=False)
        for text, fn in [('Дублировать',self.duplicate),('Экспорт настроек',self.export_config),('Сохранить шаблон',self.save_template),
            ('Проверить прокси',self.probe_proxy),('Резервная копия',self.backup),('Удалить / восстановить',self.trash),
            ('Восстановление',self.recover),('История',self.history),('Диагностика',self.diagnostics),
            ('Настроить отпечаток',self.fingerprint_window),('Проверить отпечаток',self.check_fingerprint),('Проверки на сайтах',self.checker_window)]:
            self.more.add_command(label=self.tr(text), command=lambda f=fn:self.guard(f))
        self.more_button = ttk.Button(self.actions, text=self.tr('Ещё  ▾'), command=self._open_more)
        self.more_button.pack(side='left', padx=7)
        self.trash_menu = tk.Menu(root, tearoff=False)
        self.trash_menu.add_command(label=self.tr('Восстановить'), command=lambda: self.guard(self.trash))
        self.trash_menu.add_command(label=self.tr('Удалить навсегда'), command=lambda: self.guard(self.purge_profile))
        ttk.Label(self.actions, textvariable=self.selection_text, foreground=self.colors.muted).pack(side='right')
        footer = ttk.Frame(self.main, padding=(22,10)); footer.pack(fill='x'); self.footer = footer
        ttk.Label(footer, textvariable=self.message, foreground=self.colors.muted,wraplength=420).pack(side='left')
        self.undo_button=ttk.Button(footer,text=self.tr('Отменить удаление'),command=lambda:self.guard(self.undo_delete))
        ttk.Label(footer, textvariable=self.counter, foreground=self.colors.muted).pack(side='right')
        from .notifications import Notice
        self.notice=Notice(self.main,self.message)
        for v in (self.query,self.folder,self.state): v.trace_add('write',lambda *_:self.refresh())
        self.folder_query.trace_add('write',lambda *_:self._refresh_folders())
        root.bind('<Control-n>',lambda _:self.create_button.invoke()); root.bind('<F5>',lambda _:self.guard(self.poll))
        root.bind('<Control-f>',self.focus_search)
        root.protocol('WM_DELETE_WINDOW',self.quit)
        root.bind('<Destroy>',self._cancel_poll,add='+')
        self._nav_active('profiles'); self.refresh(); self._poll_after=root.after(300,self.poll)

    def focus_search(self,_=None):
        if self.page=='proxies':
            field=self.proxy_library_view.search
        elif self.page in ('groups','extensions'):
            field=self.directory.search
        else:
            field=self.search
        field.focus_set()
        return 'break'

    def _cancel_poll(self,event):
        if event.widget is self.root and self._poll_after:
            self.root.after_cancel(self._poll_after)
            self._poll_after = None

    def _sync_summary(self):
        if self.appearance.summary:
            self.summary.pack(fill='x', padx=14, before=self.folder_button)
            self.summary.draw()
        else:
            self.summary.pack_forget()

    def preferences_window(self):
        existing = getattr(self,'preferences',None)
        if existing and existing.winfo_exists():
            existing.lift()
            existing.focus_set()
            return existing
        w = self.preferences = tk.Toplevel(self.root)
        w.title(self.tr('Настройки Extrad'))
        w.transient(self.root)
        w.resizable(False,False)
        body = ttk.Frame(w,padding=(25,18))
        body.pack(fill='both',expand=True)
        ttk.Label(body,text=self.tr('Настройки'),style='PageTitle.TLabel').pack(anchor='w',pady=(0,12))
        tabs = ttk.Notebook(body)
        tabs.pack(fill='both',expand=True)
        look = ttk.Frame(tabs,padding=16)
        browser = ttk.Frame(tabs,padding=16)
        tabs.add(look,text=self.tr('Оформление'))
        tabs.add(browser,text='Chromium')
        theme = tk.StringVar(w,self.appearance.theme)
        accent = tk.StringVar(w,self.appearance.accent)
        compact = tk.BooleanVar(w,self.appearance.compact)
        summary = tk.BooleanVar(w,self.appearance.summary)
        language = tk.StringVar(w,self.appearance.language)

        swatches = []
        def choices(label, variable, items):
            ttk.Label(look,text=self.tr(label),font=('Segoe UI',10,'bold')).pack(anchor='w',pady=(10,3))
            row = ttk.Frame(look)
            row.pack(anchor='w')
            for value, name in items:
                options = {}
                if variable is theme:
                    sample = DARK if value=='dark' else LIGHT
                    image = tk.PhotoImage(master=w,width=76,height=36)
                    image.put(sample.line,to=(0,0,76,36))
                    image.put(sample.surface,to=(1,1,75,35))
                    image.put(sample.nav,to=(1,1,12,35))
                    image.put(sample.selected,to=(12,1,28,35))
                    image.put(sample.accent,to=(57,5,70,10))
                    for y in (16,23):
                        image.put(sample.inset,to=(32,y,70,y+4))
                    swatches.append(image)
                    options = {'image':image,'compound':'top'}
                ttk.Radiobutton(row,text=self.tr(name),variable=variable,value=value,**options).pack(side='left',padx=(0,18))

        choices('Тема интерфейса',theme,[('light','Светлая'),('dark','Тёмная')])
        w.theme_previews = swatches
        choices('Акцент',accent,[('iris','Ирис'),('ocean','Океан'),('berry','Ягода')])
        choices('Язык интерфейса (после перезапуска)',language,[('ru','Русский'),('en','English')])
        ttk.Label(look,text=self.tr('Рабочая область'),font=('Segoe UI',10,'bold')).pack(anchor='w',pady=(14,3))
        ttk.Checkbutton(look,text=self.tr('Компактные строки таблиц'),variable=compact).pack(anchor='w')
        ttk.Checkbutton(look,text=self.tr('Сводка профилей в боковой панели'),variable=summary).pack(anchor='w')
        ttk.Label(browser,text=self.tr('Ядро Chromium'),font=('Segoe UI',10,'bold')).pack(anchor='w')
        core = ttk.Label(browser,text=self.life.browser or self.tr('Ядро не выбрано'),wraplength=420,foreground=self.colors.muted)
        core.pack(anchor='w',pady=(3,6))

        def select_core():
            self.settings()
            core.configure(text=self.life.browser or self.tr('Ядро не выбрано'))
        ttk.Button(browser,text=self.tr('Выбрать файл ядра…'),command=lambda:self.guard(select_core)).pack(anchor='w')
        def save():
            choice = Appearance(theme.get(),compact.get(),summary.get(),accent.get(),language.get())
            choice.save(self.appearance_path)
            self.appearance = choice
            apply_theme(self.root,choice)
            self._sync_summary()
            self.message.set(self.tr('Оформление сохранено.'))
            w.destroy()
        buttons = ttk.Frame(body)
        buttons.pack(fill='x',pady=(20,0))
        ttk.Button(buttons,text=self.tr('Сохранить'),style='Accent.TButton',command=lambda:self.guard(save)).pack(side='right')
        ttk.Button(buttons,text=self.tr('Отмена'),command=w.destroy).pack(side='right',padx=8)
        w.bind('<Escape>',lambda _:w.destroy())
        return w

    def _table(self, parent, columns):
        return managed_table(parent, columns, self.tr, self.sort, fixed=('check', 'action'))

    def refresh(self):
        if not hasattr(self,'table'): return
        if self.page in ('groups','extensions'):
            self.directory.refresh()
            return
        active = self.store.list(); trash = self.store.list(True)
        self.summary.update_counts(active)
        self.folder_marks = {r[0]:(r[1],r[2]) for r in self.store.db.execute("SELECT name,icon,color FROM workspace_folders")}
        self._folder_names = sorted(set(self.folder_marks) | {json.loads(p['config'])['folder'] for p in active+trash if json.loads(p['config'])['folder']})
        self._refresh_folders()
        selected = set(self.table.selection())
        existing = set(self.table.get_children())
        source = trash if self.trash_mode else active
        for p in source:
            c = json.loads(p['config'])
            if self.query.get().casefold() not in ' '.join([c['name'],c['description'],c['folder'],c['label'],*c['tags'],proxy_uri(c['proxy']) if c['proxy'] else '']).casefold(): continue
            if self.folder.get()!='Все папки' and c['folder']!=self.folder.get(): continue
            if self.state.get()!=self.tr('Все состояния') and self.states[p['state']]!=self.state.get(): continue
            action = '—'
            if not self.trash_mode:
                if p['id'] in getattr(self, '_geo_launches', {}):
                    action = 'Отменить'
                elif p['state']=='running':
                    action = '■ Закрыть'
                elif p['state']=='stopped':
                    action = '▷ Запуск'
            pid = p['id']
            values = ('☑' if pid in selected else '☐',c['name'],self.tr(action),self.states[p['state']],c['description'].replace('\n',' ') or '—',
                      ', '.join(c['tags'])+(' / '+c['label'] if c['label'] else ''),proxy_uri(c['proxy']) if c['proxy'] else '—')
            if pid in existing:
                existing.remove(pid)
                if self.table.item(pid,'values') != values:
                    self.table.item(pid, values=values)
            else:
                self.table.insert('', 'end', iid=pid, values=values)
        if existing:
            self.table.delete(*existing)
        self._sort(); self._selection_changed()
        if self.page=='proxies':self.proxy_library_view.refresh()
        if self.page!='proxies':
            count=len(self.table.get_children())
            if count:
                self.empty_panel.place_forget()
                if not self.actions.winfo_manager():
                    self.actions.pack(fill='x',before=self.footer)
            else:
                self._show_empty_profiles(bool(source))
                self.actions.pack_forget()
            self.counter.set(self.tr('Показано {count} из {total}').format(count=count,total=len(source)))

    def _show_empty_profiles(self, filtered):
        in_folder = self.folder.get() != 'Все папки'
        if in_folder and not self.trash_mode and not self.query.get() and self.state.get()==self.tr('Все состояния'):
            title, detail = 'Папка пуста', 'Создайте профиль в этой папке или переместите сюда существующий.'
            label, command = 'Создать профиль', self.editor
        elif filtered:
            title, detail = 'Нет совпадений', 'Измените запрос, папку или состояние профиля.'
            label, command = 'Сбросить фильтры', self.reset_filters
        elif self.trash_mode:
            title, detail = 'Корзина пуста', 'Здесь появятся профили, которые вы удалите.'
            label, command = 'К профилям', lambda: self.mode(False)
        else:
            title, detail = 'Добро пожаловать в Extrad', 'Создайте отдельный профиль для работы или откройте сохранённую копию.'
            label, command = 'Восстановить из копии', self.restore_backup
        if filtered or self.trash_mode or in_folder:
            self.welcome_actions.pack_forget()
            self.welcome_mark.pack_forget()
        else:
            self.welcome_mark.pack(before=self.empty_title,pady=(0,10))
            self.welcome_actions.pack(before=self.empty_action,pady=(0,8))
        self.empty_title.configure(text=self.tr(title))
        self.empty_detail.configure(text=self.tr(detail))
        self.empty_command = command
        self.empty_action.configure(text=self.tr(label))
        self.empty_panel.place(x=0, y=0, relwidth=1, relheight=1)
        self.empty_panel.lift()

    def _refresh_folders(self):
        if not hasattr(self,'folder_list'): return
        labels = ['Все папки',*[f for f in self._folder_names if self.folder_query.get().casefold() in f.casefold()]]
        tone=2 if self.appearance.theme=='dark' else 1
        colors={values[0]:values[tone] for values in FOLDER_COLORS.values()}
        marks=[self.folder_marks.get(name,('◇',None)) for name in labels]
        signature=(labels,marks,tone)
        if signature!=getattr(self,'_folder_signature',None):
            self.folder_list.delete(0,'end')
            for name,(icon,color) in zip(labels,marks):
                self.folder_list.insert('end',self.tr('Все профили') if name=='Все папки' else icon+'   '+name)
                if color in colors:self.folder_list.itemconfigure('end',foreground=colors[color])
            self._folder_labels=labels
            self._folder_signature=signature
        self.folder_list.selection_clear(0,'end')
        if self.folder.get() in labels: self.folder_list.selection_set(labels.index(self.folder.get()))
        current=self.folder.get()
        self.folder_more.configure(state='normal' if current in self._folder_names else 'disabled')
        if self.page=='profiles':
            self.title.set(self.tr('Корзина') if self.trash_mode else self.tr('Все профили') if current=='Все папки' else current)

    def _choose_folder(self, _=None):
        picked=self.folder_list.curselection()
        if picked:
            self.folder.set(self._folder_labels[picked[0]])
            if self.page=='proxies': self.mode(False)

    def _folder_menu(self,event=None):
        if event:
            index=self.folder_list.nearest(event.y)
            box=self.folder_list.bbox(index)
            if not box or not box[1]<=event.y<box[1]+box[3]:return
            self.folder.set(self._folder_labels[index])
        if self.folder.get() not in self._folder_names:return
        x,y=(event.x_root,event.y_root) if event else (self.folder_more.winfo_rootx(),
            self.folder_more.winfo_rooty()+self.folder_more.winfo_height())
        self.folder_menu.tk_popup(x,y)

    def delete_folder(self):
        original=self.folder.get()
        if original not in self._folder_names:return
        if messagebox.askyesno('Удалить папку',f'Удалить папку «{original}»? Профили останутся в общем списке или корзине.',
                               parent=self.root,default=messagebox.NO):
            self.life.reconcile()
            self.store.change_folder(original,None)
            self.folder.set('Все папки')

    def edit_folder(self):
        if self.folder.get() in self._folder_names:
            return self._folder_editor(self.folder.get())

    def create_folder(self):
        return self._folder_editor(None)

    def _folder_editor(self,original):
        ids=list(self.table.selection()) if original is None and self.page=='profiles' and not self.trash_mode else []
        w=tk.Toplevel(self.root)
        w.title(self.tr('Изменить папку' if original else 'Новая папка'))
        w.transient(self.root)
        panel=ttk.Frame(w,padding=20);panel.pack(fill='both',expand=True)
        ttk.Label(panel,text=self.tr('Название папки')).pack(anchor='w')
        name=tk.StringVar(w,value=original or '');entry=ttk.Entry(panel,textvariable=name,width=32);entry.pack(fill='x',pady=6)
        mark,tint=self.folder_marks.get(original,('◇',None))
        icon=tk.StringVar(w,value=mark)
        color=tk.StringVar(w,value=next((k for k,v in FOLDER_COLORS.items() if v[0]==tint),'Ирис'))
        w.color_samples=[]
        for title,variable,choices in [('Значок',icon,FOLDER_ICONS),('Цвет',color,FOLDER_COLORS)]:
            ttk.Label(panel,text=self.tr(title)).pack(anchor='w')
            options=ttk.Frame(panel);options.pack(anchor='w',pady=(2,8))
            for value in choices:
                radio=ttk.Radiobutton(options,text=self.tr(value),variable=variable,value=value)
                if variable is color:
                    sample=tk.PhotoImage(master=w,width=12,height=12)
                    sample.put(FOLDER_COLORS[value][0],to=(1,1,11,11))
                    w.color_samples.append(sample)
                    radio.configure(image=sample,compound='left')
                radio.pack(side='left',padx=(0,5))
        if ids:
            ttk.Label(panel,text=f'В новую папку войдут выбранные профили: {len(ids)}.').pack(anchor='w',pady=6)
        def save():
            label=name.get().strip()
            if ids or (original is not None and label!=original):
                self.life.reconcile()
            self.store.change_folder(original,label,icon.get(),FOLDER_COLORS[color.get()][0],ids)
            self.folder_query.set('')
            self.folder.set(label);w.destroy()
        ttk.Button(panel,text=self.tr('Сохранить' if original else 'Создать папку'),style='Accent.TButton',
                   command=lambda:self.guard(save)).pack(anchor='e',pady=6)
        w.bind('<Return>',lambda _:self.guard(save))
        w.bind('<Escape>',lambda _:w.destroy())
        entry.focus_set()
        return w

    def quick_create(self):
        number=len(self.store.list())+len(self.store.list(True))+1
        from .proxy_settings import new_environment
        environment=new_environment(browser=self.life.browser,randomize=True)
        pid=self.store.create_many([{'name':f'Профиль {number}', 'folder':'' if self.folder.get()=='Все папки' else self.folder.get(),'environment':environment}])[0]
        self.query.set(''); self.state.set(self.tr('Все состояния')); self.mode(False)
        self.table.selection_set(pid); self.table.focus(pid); self.table.see(pid)
        self.message.set('Профиль создан: часовой пояс, геолокация и языки определятся по выходному IP перед запуском.')
        return pid

    def _selection_changed(self, _=None):
        selected=set(self.table.selection())
        for pid in getattr(self,'_checked_ids',set()) ^ selected:
            if self.table.exists(pid):
                self.table.set(pid,'check','☑' if pid in selected else '☐')
        self._checked_ids = selected
        self.selection_text.set(self.tr('Выбрано: {count}').format(count=len(selected)) if selected else self.tr('Выберите профили для действий'))
        self.table.heading('check',text='☑' if selected and len(selected)==len(self.table.get_children()) else '☐')
        if hasattr(self,'delete_button'):
            states = {self.table.set(pid,'state') for pid in selected}
            waiting = selected.intersection(getattr(self,'_geo_launches',{}))
            idle = bool(selected) and states == {self.states['stopped']} and not waiting
            can_close = bool(selected) and all(
                pid in waiting or self.table.set(pid,'state') == self.states['running'] for pid in selected)
            can_trash = bool(selected) and states <= {self.states['stopped'],self.states['recovery']} and not waiting
            single = len(selected)==1
            self.fingerprint_button.configure(state='normal' if idle and single and not self.trash_mode else 'disabled')
            self.delete_button.configure(state='normal' if can_trash else 'disabled',
                text=self.tr('Восстановить' if self.trash_mode else 'Удалить'),
                style='Success.TButton' if self.trash_mode else 'Danger.TButton')
            self.purge_button.configure(state='normal' if self.trash_mode and len(selected)==1 else 'disabled')
            self.trash_menu.entryconfigure(0, state=self.delete_button.cget('state'))
            self.trash_menu.entryconfigure(1, state=self.purge_button.cget('state'))
            for button, enabled in zip(self.profile_buttons,(idle,can_close,idle and single,idle)):
                button.configure(state='normal' if enabled and not self.trash_mode else 'disabled')
            for label, enabled in (
                ('История',single), ('Сохранить шаблон',single), ('Резервная копия',single and can_trash),
                ('Настроить отпечаток',single and idle), ('Удалить / восстановить',can_trash),
                ('Проверить прокси',single), ('Восстановление',states=={self.states['recovery']}),
                ('Дублировать',bool(selected)), ('Экспорт настроек',bool(selected)),
            ):
                self.more.entryconfigure(self.tr(label),state='normal' if enabled else 'disabled')

    def select_all(self, _=None):
        self.table.selection_set(self.table.get_children())
        self._selection_changed()
        return 'break'

    def _delete_key(self, _=None):
        if not self.trash_mode and self.table.selection(): self.guard(self.trash)
        return 'break'

    def reset_filters(self):
        self.query.set(''); self.folder.set('Все папки'); self.state.set(self.tr('Все состояния'))
        self.folder_query.set(''); self.message.set(self.tr('Фильтры сброшены'))

    def trash(self):
        ids=self.selected()
        if self.trash_mode:
            changed=self.service.trash_many(ids,restore=True)
            self._undo_deleted=[pid for pid in self._undo_deleted if pid not in changed]
            self.message.set(f'Восстановлено профилей: {len(changed)}.')
        else:
            names=[json.loads(self.store.get(pid)['config'])['name'] for pid in ids]
            summary='\n'.join('• '+name for name in names[:5])
            if len(names)>5: summary+=f'\nИ ещё: {len(names)-5}'
            if not messagebox.askyesno('Удаление профилей',f'Переместить в корзину ({len(ids)})?\n\n{summary}\n\nДанные сайтов сохранятся. Профили можно восстановить.',parent=self.root):
                return
            changed=self.service.trash_many(ids)
            self._undo_deleted=changed
            self.message.set(f'В корзину перемещено: {len(changed)}.')
        self._sync_undo()
        self.refresh()

    def _sync_undo(self):
        if self._undo_deleted: self.undo_button.pack(side='left',padx=10)
        else: self.undo_button.pack_forget()

    def purge_profile(self):
        ids = self.selected()
        if not self.trash_mode or len(ids) != 1:
            raise ValueError('Выберите один профиль в корзине.')
        pid = ids[0]
        name = json.loads(self.store.get(pid)['config'])['name']
        if not messagebox.askyesno(
            'Удалить профиль навсегда',
            f'Удалить «{name}» вместе с данными сайтов, историей настроек и паролем прокси?\n\n'
            'Сохранённые резервные копии и записи в библиотеке прокси сохранятся.',
            parent=self.root, default=messagebox.NO,
        ):
            return
        try:
            self.service.purge(pid)
            self.message.set(self.tr('Профиль удалён окончательно.'))
        finally:
            self._undo_deleted = [item for item in self._undo_deleted if item != pid]
            self._sync_undo()
            self.refresh()

    def undo_delete(self):
        if not self._undo_deleted: return
        changed=self.service.trash_many(self._undo_deleted,restore=True)
        self._undo_deleted=[]; self._sync_undo()
        self.reset_filters(); self.mode(False)
        for pid in changed:
            if self.table.exists(pid): self.table.selection_add(pid)
        self.message.set(f'Удаление отменено. Восстановлено: {len(changed)}.')

    def toggle_all(self):
        ids=self.table.get_children()
        if ids and len(self.table.selection())==len(ids): self.table.selection_remove(*ids)
        elif ids: self.table.selection_set(ids)

    def _row_click(self,event):
        pid=self.table.identify_row(event.y); column=self.table.identify_column(event.x)
        if not pid or self.table.identify_region(event.x,event.y)!='cell': return
        if column=='#1':
            # Treeview already selected the clicked row; Ctrl/Shift remain available.
            self._selection_changed()
        elif column=='#3':
            if self.table.set(pid,'action') == '—':
                return
            previous=getattr(self,'_last_row_action',('',0))
            now=time.monotonic()
            if previous[0]==pid and now-previous[1]<0.5: return
            self._last_row_action=(pid,now)
            def act():
                pending = getattr(self,'_geo_launches',{})
                if pid in pending:
                    pending.pop(pid)
                    self.message.set('Ожидание запуска отменено.')
                elif self.store.get(pid)['state']=='running':
                    self.life.stop(pid)
                else:
                    self.launch_profile(pid)
            self.guard(act)

    def _checkbox_click(self,event):
        pid=self.table.identify_row(event.y)
        if pid and self.table.identify_column(event.x)=='#1':
            if pid in self.table.selection(): self.table.selection_remove(pid)
            else: self.table.selection_add(pid)
            self._selection_changed()
            return 'break'

    def _row_edit(self,event):
        pid=self.table.identify_row(event.y)
        if pid and self.table.identify_column(event.x)=='#1':
            return self._checkbox_click(event)
        if not self.trash_mode and pid and self.table.identify_column(event.x) not in ('#1','#3'): self.guard(lambda:self.editor(pid))
        return 'break'

    def _context_menu(self,event):
        pid=self.table.identify_row(event.y)
        if pid:
            if pid not in self.table.selection(): self.table.selection_set(pid)
            self._selection_changed()
            menu = self.trash_menu if self.trash_mode else self.more
            menu.tk_popup(event.x_root,event.y_root)

    def _open_more(self):
        self.more.tk_popup(self.more_button.winfo_rootx(),self.more_button.winfo_rooty()+self.more_button.winfo_height())

    def _keyboard_menu(self, _):
        selected = self.table.selection()
        if selected:
            pid = self.table.focus()
            if pid not in selected:
                pid = selected[0]
            self.table.see(pid)
            box = self.table.bbox(pid,'name')
            if box:
                x,y,_,height = box
                menu = self.trash_menu if self.trash_mode else self.more
                menu.tk_popup(self.table.winfo_rootx()+x,self.table.winfo_rooty()+y+height)
        return 'break'

    def _sort(self):
        if self.sort_column not in self.table['columns']: return
        current = self.table.get_children()
        ordered = sorted(current, key=lambda uid: (self.table.set(uid,self.sort_column).casefold(),uid), reverse=self.sort_reverse)
        if list(current) != ordered:
            self.table.set_children('', *ordered)
        for i, uid in enumerate(ordered):
            tags = ('odd' if i%2 else 'even',)
            if self.table.set(uid,'state') == self.states['recovery']:
                tags += ('recovery',)
            if self.table.item(uid,'tags') != tags:
                self.table.item(uid,tags=tags)

    def sort(self,column):
        if self.page=='proxies':
            if column in self.proxy_table['columns']:
                for index,(_,pid) in enumerate(sorted((self.proxy_table.set(p,column).casefold(),p) for p in self.proxy_table.get_children())):
                    self.proxy_table.move(pid,'',index)
            return
        self.sort_reverse=not self.sort_reverse if column==self.sort_column else False
        self.sort_column=column; self._sort()

    def mode(self,trash):
        if hasattr(self,'directory'):self.directory.pack_forget()
        self.page='profiles'; self.trash_mode=trash
        self.sidebar.pack(side='left',fill='y',before=self.main)
        self.filters.pack(fill='x',before=self.profile_area if self.profile_area.winfo_manager() else self.footer)
        self.title.set(self.tr('Корзина' if trash else 'Все профили'))
        self.proxy_area.pack_forget()
        self.actions.pack(fill='x',before=self.footer)
        self.profile_area.pack(fill='both',expand=True,before=self.actions)
        if trash:
            for button in [*self.profile_buttons, self.fingerprint_button, self.more_button]:
                button.pack_forget()
            self.purge_button.pack(side='left',padx=(7,0),after=self.delete_button)
        else:
            self.purge_button.pack_forget()
            for button in self.profile_buttons:
                button.pack(side='left', padx=(0 if button is self.launch_button else 7,0), before=self.delete_button)
            self.fingerprint_button.pack(side='left',padx=(7,0),after=self.delete_button)
            self.more_button.pack(side='left',padx=7,after=self.fingerprint_button)
        self.create_button.configure(text=self.tr('+ Создать профиль'),command=lambda:self.guard(self.editor))
        self.quick_button.configure(text=self.tr('⚡ Быстрый профиль'),command=lambda:self.guard(self.quick_create))
        self.state_filter.configure(state='readonly'); self.import_button.configure(state='normal')
        self._nav_active('trash' if trash else 'profiles'); self.refresh()

    def _nav_active(self,key):
        for name,button in self.nav.items():
            button.configure(bg=self.colors.nav_active if name==key else self.colors.nav, fg=self.colors.nav_text if name==key else self.colors.nav_text)

    def show_directory(self,page):
        from .workspace_directory import Directory
        self.page=page
        self.title.set(self.tr('Группы' if page=='groups' else 'Расширения'))
        for widget in (self.filters,self.actions,self.proxy_area,self.profile_area,self.sidebar):
            widget.pack_forget()
        if hasattr(self,'directory'):self.directory.pack_forget()
        if page not in self.directories:
            self.directories[page] = Directory(self.main,self,page)
        self.directory = self.directories[page]
        self.directory.pack(fill='both',expand=True,before=self.footer)
        self.quick_button.configure(text=self.tr('К профилям'),command=lambda:self.mode(False))
        self.create_button.configure(text=self.tr('Создать группу' if page=='groups' else 'Открыть расширения'),
            command=lambda:self.guard(self.create_folder if page=='groups' else self.directory.open))
        self._nav_active(page);self.directory.refresh()

    def show_proxies(self):
        if hasattr(self,'directory'):self.directory.pack_forget()
        self.page='proxies'; self.title.set(self.tr('Прокси'))
        self.sidebar.pack_forget()
        if not hasattr(self,'proxy_library_view'):
            from .proxy_library_ui import ProxyLibraryView
            self.proxy_library_view=ProxyLibraryView(self.proxy_area,self)
            self.proxy_library_view.pack(fill='both',expand=True)
            self.proxy_table=self.proxy_library_view.table
        self.filters.pack_forget()
        self.profile_area.pack_forget(); self.actions.pack_forget()
        self.proxy_area.pack(fill='both',expand=True,before=self.footer)
        self.create_button.configure(text=self.tr('+ Добавить прокси'),command=lambda:self.guard(self.proxy_library_view.open_add))
        self.quick_button.configure(text=self.tr('Импорт прокси'),command=lambda:self.guard(self.proxy_library_view.open_import))
        self.state_filter.configure(state='disabled'); self.import_button.configure(state='disabled')
        self._nav_active('proxies'); self.refresh()

    def assign_proxy(self,preferred_pid=None):
        from .proxy_assign_ui import open_assignment
        if preferred_pid is None and self.table.selection():
            preferred_pid=self.table.selection()[0]
        return open_assignment(self,preferred_pid)

    def probe_route(self):
        from .proxy_ui import open_proxy_check
        view=self.proxy_library_view
        if not view.table.selection():
            return open_proxy_check(self)
        row=view.selected(True)[0]
        return open_proxy_check(self,proxy_uri(row['endpoint']),view.credentials(row))

    def probe_proxy(self):
        selected=self.table.selection()
        return self._check_profile_proxy(selected[0] if selected else None)

    def _check_profile_proxy(self,pid):
        from .proxy_ui import open_proxy_check
        proxy=json.loads(self.store.get(pid)['config'])['proxy'] if pid else None
        credentials=None
        if proxy and proxy['auth']=='managed':
            from .proxy_vault import load_proxy
            credentials=load_proxy(self.store,pid,proxy)
        return open_proxy_check(self,proxy_uri(proxy) if proxy else '',credentials)

"""Desktop workspace for browser profiles."""
import json
import time
from collections import Counter
import tkinter as tk
from tkinter import ttk, messagebox
from .ui import STATES
from .service import Profiles
from .templates import Templates
from .model import proxy_uri

from .appearance import Appearance, DARK, LIGHT, apply_theme, palette
from .brand import load_icons
from .table_controls import managed_table
from .profile_table_ui import ProfileRowControls, column_at
from .ui_components import GroupTabs, SearchBox, center_dialog, dialog_heading, hint, icon, tool_button, tool_menu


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
        self._folder_names = []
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
        root.geometry(f'{min(1280,max_width)}x{min(790,max_height)}')
        root.minsize(min(900,max_width), min(560,max_height))
        root.rowconfigure(0, weight=1)
        root.columnconfigure(2, weight=1)
        self._build_rail()
        ttk.Separator(root, orient='vertical', style='Rule.TSeparator').grid(row=0,column=1,sticky='ns')
        self.main = ttk.Frame(root)
        self.main.grid(row=0,column=2,sticky='nsew')
        self.main.columnconfigure(0,weight=1)
        self.main.rowconfigure(3,weight=1)
        self._build_header()
        self._build_profile_page()
        self._build_profile_actions()
        self.proxy_area = ttk.Frame(self.main, padding=(18,0))
        self.footer = ttk.Frame(self.main, padding=(18,6))
        self.footer.grid(row=5,column=0,sticky='ew')
        ttk.Label(self.footer,textvariable=self.message,style='Muted.TLabel',wraplength=410).pack(side='left')
        self.undo_button = ttk.Button(self.footer,text=self.tr('Отменить удаление'),command=lambda:self.guard(self.undo_delete))
        from .workspace_summary import ProfileSummary
        self.summary = ProfileSummary(self.footer)
        self._sync_summary()
        from .notifications import Notice
        self.notice = Notice(self.main,self.message)
        for variable in (self.query,self.folder,self.state):
            variable.trace_add('write',lambda *_:self.refresh())
        root.bind('<Control-n>',lambda _:self.create_button.invoke())
        root.bind('<F5>',lambda _:self.guard(self.poll))
        root.bind('<Control-f>',self.focus_search)
        root.bind('<Control-KeyPress>',self._workspace_shortcut,add='+')
        root.protocol('WM_DELETE_WINDOW',self.quit)
        root.bind('<Destroy>',self._cancel_poll,add='+')
        self.mode(False)
        self._poll_after = root.after(300,self.poll)

    def _build_rail(self):
        p = self.colors
        rail = tk.Frame(self.root, bg=p.nav, width=56)
        rail.grid(row=0,column=0,sticky='ns')
        rail.pack_propagate(False)
        logo, self.brand_icon = load_icons(self.root)
        self.root.iconphoto(True,logo,self.brand_icon)
        mark = tk.Button(rail, image=self.brand_icon, text='Extrad', command=lambda:self.mode(False),
                         bg=p.nav, activebackground=p.nav_active, bd=0, relief='flat', cursor='hand2')
        mark.pack(pady=(6,5))
        hint(mark, self.tr('Профили'))
        tk.Frame(rail,bg=p.line,height=1).pack(fill='x',padx=12,pady=(0,7))
        self.nav, self.nav_marks = {}, {}
        navigation = [
            ('profiles','user-round','Профили',lambda:self.mode(False)),
            ('proxies','wifi','Прокси',self.show_proxies),
            ('extensions','puzzle','Расширения',lambda:self.show_directory('extensions')),
            ('groups','folder-open','Группы',lambda:self.show_directory('groups')),
            ('team','users-round','Команда',self.team_window),
            ('templates','layers','Шаблоны',self.template_window),
            ('backup','archive','Копии',self.backup_window),
            ('trash','trash','Корзина',lambda:self.mode(True)),
        ]
        for key, glyph, label, command in navigation:
            if key == 'templates':
                tk.Frame(rail,bg=p.line,height=1).pack(fill='x',padx=15,pady=7)
            slot = tk.Frame(rail,bg=p.nav)
            slot.pack(fill='x',pady=2)
            marker = tk.Frame(slot,bg=p.nav,width=3)
            marker.place(x=0,rely=.5,anchor='w',height=19)
            button = tool_button(slot,self.tr(label),glyph,lambda fn=command:self.guard(fn),
                                 only_icon=True,style='Rail.TButton',size=20)
            button.pack()
            self.nav[key], self.nav_marks[key] = button, marker
        for glyph,label,cmd in [('settings','Настройки',self.preferences_window),
                                 ('circle-question-mark','Справка',self.help)]:
            tool_button(rail,self.tr(label),glyph,lambda fn=cmd:self.guard(fn),
                        only_icon=True,style='Rail.TButton',size=20).pack(side='bottom',pady=(2,5))

    def _build_header(self):
        head = ttk.Frame(self.main,padding=(18,8,18,8))
        head.grid(row=0,column=0,sticky='ew')
        head.columnconfigure(0, weight=1)
        self.group_tabs = GroupTabs(head,self.folder.set,self._group_menu,self.tr)
        self.group_tabs.grid(row=0,column=0,sticky='ew',padx=(0,8))
        self.page_title = ttk.Label(head,textvariable=self.title,style='PageTitle.TLabel')
        self.header_search = SearchBox(head,self.query,self.tr('Найти профиль…'),width=20)
        self.search = self.header_search.entry
        self.header_search.grid(row=0,column=1,sticky='ew',padx=(0,8))
        self.quick_button = ttk.Button(head, style='GhostIcon.TButton',compound='image',cursor='hand2')
        self.quick_button.grid(row=0,column=2,padx=(0,7))
        hint(self.quick_button,lambda:self.quick_button.cget('text'))
        self.create_button = ttk.Button(head,style='Accent.TButton',compound='left',cursor='hand2')
        self.create_button.grid(row=0,column=3)
        ttk.Separator(self.main,style='Rule.TSeparator').grid(row=1,column=0,sticky='ew')

    def _build_profile_page(self):
        tr = self.tr
        self.filters = ttk.Frame(self.main,padding=(18,13,18,12))
        bar = self.filters
        group_button = tool_button(bar,tr('Группы'),'folder-open',lambda:self._group_menu(group_button))
        group_button.pack(side='left')
        state_menu = tk.Menu(bar,tearoff=False)
        for label in (tr('Все состояния'),*self.states.values()):
            state_menu.add_radiobutton(label=label,variable=self.state,value=label)
        state_menu.add_separator()
        state_menu.add_command(label=tr('Сбросить фильтры'),command=self.reset_filters)
        self.state_filter = tool_menu(bar,tr('Фильтры'),'list-filter',state_menu)
        self.state_filter.pack(side='left',padx=6)
        ttk.Label(bar,textvariable=self.counter,style='Muted.TLabel').pack(side='left',padx=4)
        self.profile_area = ttk.Frame(self.main,padding=(18,0,18,0))
        self.table = self._table(self.profile_area, [
            ('check','☐',36),('action','',44),('name','Название',230),('state','Состояние',155),
            ('tags','Теги / статус',145),('proxy','Прокси',175),('notes','Заметки',150),('menu','',40)])
        from .table_controls import TableColumns
        self.profile_columns = TableColumns(bar,self.table,self.store.root/'profile-columns.json',
                                             {'name','action','check','menu'},default_hidden=('notes',))
        self.profile_columns.button(bar).pack(side='right')
        sort_menu = tk.Menu(bar,tearoff=False)
        for key in ('name','state','tags','proxy','notes'):
            sort_menu.add_command(label=self.table.heading(key,'text'),command=lambda col=key:self.sort(col))
        self.sort_button = tool_menu(bar,tr('Сортировка'),'arrow-down-up',sort_menu)
        self.sort_button.pack(side='right',padx=6)
        self.import_button = tool_button(bar,tr('Импорт'),'upload',lambda:self.guard(self.import_config),
                                        only_icon=True,style='GhostIcon.TButton')
        self.import_button.pack(side='right',padx=2)
        tool_button(bar,tr('Обновить'),'rotate-ccw',lambda:self.guard(self.poll),
                    only_icon=True,style='GhostIcon.TButton').pack(side='right',padx=2)
        self.table.heading('check',command=self.toggle_all)
        self.table.tag_configure('recovery', foreground=self.colors.warning)
        self.table.bind('<<TreeviewSelect>>',self._selection_changed)
        self.table.bind('<Button-1>',self._checkbox_click)
        self.table.bind('<ButtonRelease-1>',self._row_click)
        self.table.bind('<Double-1>',self._row_edit)
        self.table.bind('<Button-3>',self._context_menu)
        self.table.bind('<Shift-F10>',self._keyboard_menu)
        self.table.bind('<KeyPress-Menu>',self._keyboard_menu)
        self.table.bind('<Return>',lambda _:self._activate_row(self.table.focus()))
        self.table.bind('<Delete>',self._delete_key)
        self.table.bind('<Control-a>',self.select_all)
        self.table.bind('<Escape>',lambda _:self.table.selection_remove(self.table.selection()))
        self.row_controls = ProfileRowControls(self.table,tr,self._activate_row,self._row_menu)
        self.empty_panel = ttk.Frame(self.profile_area)
        content = ttk.Frame(self.empty_panel)
        content.place(relx=.5,rely=.46,anchor='center')
        self.welcome_mark = ttk.Label(content,image=self.brand_icon)
        self.welcome_mark.pack(pady=(0,12))
        self.empty_title = ttk.Label(content,font=('Segoe UI Semibold',16))
        self.empty_title.pack()
        self.empty_detail = ttk.Label(content,style='Muted.TLabel',anchor='center',justify='center',wraplength=400)
        self.empty_detail.pack(pady=(5,16))
        self.empty_action = ttk.Button(content,command=lambda:self.guard(self.empty_command))
        self.welcome_actions = ttk.Frame(content)
        tool_button(self.welcome_actions,tr('Создать профиль'),'plus',lambda:self.guard(self.editor),
                    primary=True).pack(side='left',padx=4)
        tool_button(self.welcome_actions,tr('Импорт'),'upload',lambda:self.guard(self.import_config)).pack(side='left',padx=4)

    def _build_profile_actions(self):
        bar = self.actions = ttk.Frame(self.main,style='Dock.TFrame',padding=(8,6))
        tr = self.tr
        ttk.Label(bar,textvariable=self.selection_text,background=self.colors.inset,
                  font=('Segoe UI Semibold',9)).pack(side='left',padx=(6,10))
        self.launch_button = tool_button(bar,tr('Запустить'),'play',lambda:self.guard(self.launch),style='Dock.TButton')
        self.profile_buttons = [self.launch_button]
        for text,glyph,cmd in [('Закрыть','square',self.stop),
                               ('Изменить','pencil',lambda:self.editor(self.selected()[0])),
                               ('Теги и папка','tag',self.organize_window)]:
            self.profile_buttons.append(tool_button(bar,tr(text),glyph,lambda fn=cmd:self.guard(fn),
                                                   style='Dock.TButton',only_icon=text!='Закрыть'))
        self.delete_button = tool_button(bar,tr('Удалить'),'trash',lambda:self.guard(self.trash),only_icon=True)
        self.purge_button = tool_button(bar,tr('Удалить навсегда'),'trash',lambda:self.guard(self.purge_profile),
                                        style='Danger.TButton')
        self.fingerprint_button = tool_button(bar,tr('Отпечаток'),'sliders-horizontal',
                                              lambda:self.guard(self.fingerprint_window),style='Dock.TButton')
        self.more = tk.Menu(self.root,tearoff=False)
        for label, cmd in [('Изменить',lambda:self.editor(self.selected()[0])),
                           ('Настроить отпечаток',self.fingerprint_window),
                           ('Назначить прокси',self.assign_proxy), ('Теги и папка',self.organize_window),
                           ('Дублировать',self.duplicate), ('Экспорт настроек',self.export_config),
                           ('Сохранить шаблон',self.save_template), ('Проверить прокси',self.probe_proxy),
                           ('Резервная копия',self.backup), ('Восстановление',self.recover),
                           ('История',self.history), ('Диагностика',self.diagnostics),
                           ('Проверить отпечаток',self.check_fingerprint),('Проверки на сайтах',self.checker_window),
                           ('Удалить / восстановить',self.trash)]:
            if label in ('Дублировать','История','Удалить / восстановить'):
                self.more.add_separator()
            self.more.add_command(label=tr(label),command=lambda fn=cmd:self.guard(fn))
        self.more_button = tool_button(bar,tr('Ещё'),'ellipsis',self._open_more,only_icon=True,style='Dock.TButton')
        self.trash_menu = tk.Menu(self.root,tearoff=False)
        self.trash_menu.add_command(label=tr('Восстановить'),command=lambda:self.guard(self.trash))
        self.trash_menu.add_command(label=tr('Удалить навсегда'),command=lambda:self.guard(self.purge_profile))
        self.dismiss_selection = tool_button(bar,tr('Снять выделение'),'x',
            lambda:self.table.selection_remove(self.table.selection()),only_icon=True,style='Dock.TButton')

    def focus_search(self,_=None):
        if self.page=='proxies':
            field=self.proxy_library_view.search
        elif self.page in ('groups','extensions'):
            field=self.directory.search
        else:
            field=self.search
        field.focus_set()
        return 'break'

    def _workspace_shortcut(self,event):
        # Windows reports Cyrillic keysyms on the Russian layout and stable virtual key codes.
        if event.keycode==0x46:
            return self.focus_search()
        if event.keycode==0x4E:
            self.create_button.invoke()
            return 'break'

    def _cancel_poll(self,event):
        if event.widget is self.root and self._poll_after:
            self.root.after_cancel(self._poll_after)
            self._poll_after = None

    def _sync_summary(self):
        if self.appearance.summary and self.page=='profiles':
            self.summary.pack(side='right')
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
        dialog_heading(body,self.tr('Настройки'),'settings')
        center_dialog(w,self.root)
        search_text = tk.StringVar(w)
        search = SearchBox(body,search_text,self.tr('Найти настройку…'),width=35)
        search.pack(fill='x',pady=(0,10))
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

        swatches, sections = [], []
        def settings_section(parent, label, keywords):
            section = ttk.Frame(parent)
            section.pack(fill='x')
            ttk.Label(section,text=self.tr(label),font=('Segoe UI Semibold',10)).pack(anchor='w',pady=(8,4))
            sections.append((parent,section,' '.join(self.tr(term) for term in [label,*keywords]).casefold()))
            return section

        def choices(label, variable, items):
            row = settings_section(look,label,[name for _,name in items])
            options_row = ttk.Frame(row)
            options_row.pack(anchor='w')
            for value, name in items:
                options = {}
                if variable is theme:
                    sample = DARK if value=='dark' else LIGHT
                    image = tk.PhotoImage(master=w,width=76,height=36)
                    image.put(sample.line,to=(0,0,76,36))
                    image.put(sample.surface,to=(1,1,75,35))
                    image.put(sample.nav,to=(1,1,12,35))
                    image.put(sample.selected,to=(3,13,10,21))
                    image.put(sample.accent,to=(57,5,70,10))
                    for y in (16,23):
                        image.put(sample.inset,to=(32,y,70,y+4))
                    swatches.append(image)
                    options = {'image':image,'compound':'top'}
                ttk.Radiobutton(options_row,text=self.tr(name),variable=variable,value=value,**options).pack(side='left',padx=(0,18))

        choices('Тема интерфейса',theme,[('light','Светлая'),('dark','Тёмная')])
        w.theme_previews = swatches
        choices('Акцент',accent,[('mono','Графит'),('iris','Ирис'),('ocean','Океан'),('berry','Ягода')])
        choices('Язык интерфейса (после перезапуска)',language,[('ru','Русский'),('en','English')])
        workspace = settings_section(look,'Рабочая область',['Компактные строки таблиц','Сводка под таблицей профилей'])
        ttk.Checkbutton(workspace,text=self.tr('Компактные строки таблиц'),variable=compact).pack(anchor='w')
        ttk.Checkbutton(workspace,text=self.tr('Сводка под таблицей профилей'),variable=summary).pack(anchor='w')
        engine = settings_section(browser,'Ядро Chromium',['Выбрать файл ядра…'])
        core = ttk.Label(engine,text=self.life.browser or self.tr('Ядро не выбрано'),wraplength=420,foreground=self.colors.muted)
        core.pack(anchor='w',pady=(3,6))

        def select_core():
            self.settings()
            core.configure(text=self.life.browser or self.tr('Ядро не выбрано'))
        ttk.Button(engine,text=self.tr('Выбрать файл ядра…'),command=lambda:self.guard(select_core)).pack(anchor='w')
        empty = ttk.Label(body,text=self.tr('Нет совпадений'),anchor='center',style='Muted.TLabel')
        def filter_settings(*_):
            term = search_text.get().strip().casefold()
            visible = set()
            for page,section,keywords in sections:
                section.pack_forget()
                if term in keywords or term in str(tabs.tab(page,'text')).casefold():
                    section.pack(fill='x')
                    visible.add(str(page))
            for page in (look,browser):
                tabs.tab(page,state='normal' if str(page) in visible else 'disabled')
            if visible:
                empty.place_forget()
                if tabs.select() not in visible:
                    tabs.select(next(page for page in tabs.tabs() if page in visible))
            else:
                empty.place(in_=tabs,relx=.5,rely=.5,anchor='center')
        search_text.trace_add('write',filter_settings)
        def focus_settings(event):
            if event.keycode==0x46 or event.keysym.lower()=='f':
                search.entry.focus_set()
                return 'break'
        w.bind('<Control-KeyPress>',focus_settings)
        def save():
            choice = Appearance(theme.get(),compact.get(),summary.get(),accent.get(),language.get())
            choice.save(self.appearance_path)
            self.appearance = choice
            apply_theme(self.root,choice)
            self._sync_summary()
            self._nav_active('trash' if self.page=='profiles' and self.trash_mode else self.page)
            self.group_tabs.draw()
            self.row_controls.schedule()
            self.message.set(self.tr('Оформление сохранено.'))
            w.destroy()
        buttons = ttk.Frame(body)
        buttons.pack(fill='x',pady=(20,0))
        ttk.Button(buttons,text=self.tr('Сохранить'),style='Accent.TButton',command=lambda:self.guard(save)).pack(side='right')
        ttk.Button(buttons,text=self.tr('Отмена'),command=w.destroy).pack(side='right',padx=8)
        w.bind('<Escape>',lambda _:w.destroy())
        w.update_idletasks()
        w.minsize(w.winfo_reqwidth(),w.winfo_reqheight())
        w.after_idle(search.entry.focus_set)
        return w

    def _table(self, parent, columns):
        return managed_table(parent, columns, self.tr, self.sort, fixed=('check', 'action', 'menu'))

    def refresh(self):
        if not hasattr(self,'table'): return
        if self.page in ('groups','extensions'):
            self.directory.refresh()
            return
        active = self.store.list(); trash = self.store.list(True)
        self.summary.update_counts(active)
        self.folder_marks = {r[0]:(r[1],r[2]) for r in self.store.db.execute("SELECT name,icon,color FROM workspace_folders")}
        self._folder_names = sorted(set(self.folder_marks) | {json.loads(p['config'])['folder'] for p in active+trash if json.loads(p['config'])['folder']})
        source = trash if self.trash_mode else active
        counts = Counter(json.loads(row['config'])['folder'] for row in source)
        self._refresh_groups(counts, len(source))
        self.row_controls.data = {}
        selected = set(self.table.selection())
        existing = set(self.table.get_children())
        for p in source:
            c = json.loads(p['config'])
            if self.query.get().casefold() not in ' '.join([c['name'],c['description'],c['folder'],c['label'],*c['tags'],proxy_uri(c['proxy']) if c['proxy'] else '']).casefold(): continue
            if self.folder.get()!='Все папки' and c['folder']!=self.folder.get(): continue
            if self.state.get()!=self.tr('Все состояния') and self.states[p['state']]!=self.state.get(): continue
            pid = p['id']
            action = None
            if not self.trash_mode:
                if pid in getattr(self, '_geo_launches', {}):
                    action = 'cancel'
                elif p['state'] == 'running':
                    action = 'stop'
                elif p['state'] == 'stopped':
                    action = 'play'
            chips = (*c['tags'], *((c['label'],) if c['label'] else ()))
            self.row_controls.data[pid] = (action,p['state'],chips)
            values = ('☑' if pid in selected else '☐', {'play':'▶','stop':'■','cancel':'■'}.get(action,''),
                      c['name'],self.states[p['state']],', '.join(chips),
                      proxy_uri(c['proxy']) if c['proxy'] else '—',c['description'].replace('\n',' ') or '—','⋯')
            if pid in existing:
                existing.remove(pid)
                if self.table.item(pid,'values') != values:
                    self.table.item(pid, values=values)
            else:
                self.table.insert('', 'end', iid=pid, values=values)
        if existing:
            self.table.delete(*existing)
        self._sort()
        self._selection_changed()
        self.row_controls.schedule()
        if self.page=='proxies':
            self.proxy_library_view.refresh()
        else:
            count = len(self.row_controls.data)
            if count:
                self.empty_panel.place_forget()
            else:
                self._show_empty_profiles(bool(source))
            self.counter.set(self.tr('Показано {count} из {total}').format(count=count,total=len(source)))
            self.state_filter.configure(text=self.tr('Фильтры') if self.state.get()==self.tr('Все состояния') else self.state.get())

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
            title, detail = 'Пока нет профилей', 'Создайте первый профиль или импортируйте сохранённые настройки.'
            label, command = 'Создать профиль', self.editor
        if filtered or self.trash_mode or in_folder:
            self.welcome_actions.pack_forget()
            self.empty_action.pack()
            glyph = 'trash' if self.trash_mode else 'folder-open' if in_folder else 'search'
            self.welcome_mark.configure(image=icon(self.empty_panel,glyph,32))
        else:
            self.empty_action.pack_forget()
            self.welcome_actions.pack()
            self.welcome_mark.configure(image=self.brand_icon)
        self.empty_title.configure(text=self.tr(title))
        self.empty_detail.configure(text=self.tr(detail))
        self.empty_command = command
        self.empty_action.configure(text=self.tr(label))
        self.empty_panel.place(x=0, y=0, relwidth=1, relheight=1)
        self.empty_panel.lift()

    def _refresh_groups(self, counts, total):
        current = self.folder.get()
        tabs = [('Все папки',self.tr('Все'),total,None)]
        for name in self._folder_names:
            mark,color = self.folder_marks.get(name,('',None))
            tabs.append((name,(mark+' '+name) if mark else name,counts[name],color))
        self.group_tabs.set_groups(
            tabs,current)
        if self.page=='profiles':
            self.title.set(self.tr('Корзина') if self.trash_mode else self.tr('Все профили') if current=='Все папки' else current)

    def _group_menu(self, anchor):
        if not hasattr(self,'group_menu'):
            self.group_menu = tk.Menu(self.root,tearoff=False)
        menu = self.group_menu
        menu.delete(0,'end')
        for name in ('Все папки', *self._folder_names):
            menu.add_radiobutton(label=self.tr('Все профили') if name=='Все папки' else name,
                                 variable=self.folder,value=name)
        menu.add_separator()
        menu.add_command(label=self.tr('Найти группу…'),command=self._find_group)
        menu.add_command(label=self.tr('Создать группу'),command=lambda:self.guard(self.create_folder))
        if self.folder.get() in self._folder_names:
            menu.add_command(label=self.tr('Изменить папку'),command=lambda:self.guard(self.edit_folder))
            menu.add_command(label=self.tr('Удалить папку'),command=lambda:self.guard(self.delete_folder))
        try:
            menu.tk_popup(anchor.winfo_rootx(),anchor.winfo_rooty()+anchor.winfo_height())
        finally:
            menu.grab_release()

    def _find_group(self):
        self.show_directory('groups')
        self.directory.search.focus_set()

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
        dialog_heading(panel,w.title(),'folder-open' if original else 'folder-plus')
        center_dialog(w,self.root)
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
            if selected and self.page=='profiles':
                self.actions.grid(row=4,column=0,pady=(7,3))
            else:
                self.actions.grid_remove()
            self.fingerprint_button.configure(state='normal' if idle and single and not self.trash_mode else 'disabled')
            self.delete_button.configure(state='normal' if can_trash else 'disabled',
                text=self.tr('Восстановить' if self.trash_mode else 'Удалить'),
                style='Success.TButton' if self.trash_mode else 'Danger.TButton',
                image=icon(self.actions,'rotate-ccw' if self.trash_mode else 'trash'))
            self.purge_button.configure(state='normal' if self.trash_mode and len(selected)==1 else 'disabled')
            self.trash_menu.entryconfigure(0, state=self.delete_button.cget('state'))
            self.trash_menu.entryconfigure(1, state=self.purge_button.cget('state'))
            for button, enabled in zip(self.profile_buttons,(idle,can_close,idle and single,idle)):
                button.configure(state='normal' if enabled and not self.trash_mode else 'disabled')
            for label, enabled in (
                ('Изменить',idle and single),('Назначить прокси',idle and single),('Теги и папка',idle),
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

    def _activate_row(self,pid):
        if not pid or self.trash_mode or pid not in self.row_controls.data:
            return
        def act():
            pending = getattr(self,'_geo_launches',{})
            if pid in pending:
                pending.pop(pid)
                self.message.set('Ожидание запуска отменено.')
            elif self.store.get(pid)['state']=='running':
                self.life.stop(pid)
            elif self.store.get(pid)['state']=='stopped':
                self.launch_profile(pid)
        previous = getattr(self,'_last_row_action',('',0))
        now = time.monotonic()
        if previous[0] != pid or now-previous[1] >= 0.5:
            self._last_row_action = (pid,now)
            self.guard(act)

    def _row_menu(self,pid,anchor):
        if pid not in self.table.selection():
            self.table.selection_set(pid)
        self.table.focus(pid)
        self._selection_changed()
        menu = self.trash_menu if self.trash_mode else self.more
        menu.tk_popup(anchor.winfo_rootx(),anchor.winfo_rooty()+anchor.winfo_height())

    def _row_click(self,event):
        pid = self.table.identify_row(event.y)
        if not pid or self.table.identify_region(event.x,event.y)!='cell':
            return
        column = column_at(self.table,event.x)
        if column=='check':
            self._selection_changed()
        elif column=='action':
            self._activate_row(pid)
        elif column=='menu':
            self._context_menu(event)

    def _checkbox_click(self,event):
        pid=self.table.identify_row(event.y)
        if pid and column_at(self.table,event.x)=='check':
            if pid in self.table.selection(): self.table.selection_remove(pid)
            else: self.table.selection_add(pid)
            self._selection_changed()
            return 'break'

    def _row_edit(self,event):
        pid=self.table.identify_row(event.y)
        if pid and column_at(self.table,event.x)=='check':
            return self._checkbox_click(event)
        if not self.trash_mode and pid and column_at(self.table,event.x) not in ('check','action','menu'): self.guard(lambda:self.editor(pid))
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
        for uid in ordered:
            tags = ()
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
        if column not in ('name','state','tags','proxy','notes'):
            return
        self.sort_reverse=not self.sort_reverse if column==self.sort_column else False
        self.sort_column=column
        self.sort_button.configure(text=self.table.heading(column,'text')+(' ↓' if self.sort_reverse else ' ↑'))
        self._sort()
        self.row_controls.schedule()

    def _page_header(self, key, title, primary, primary_icon, primary_command,
                     secondary, secondary_icon, secondary_command):
        if key == 'profiles':
            self.group_tabs.grid()
            self.page_title.grid_remove()
        else:
            self.group_tabs.grid_remove()
            self.page_title.configure(image=icon(self.main, {'trash':'trash','proxies':'wifi',
                                      'groups':'folder-open','extensions':'puzzle'}[key],20),compound='left')
            self.page_title.grid(row=0,column=0,sticky='w')
        if key in ('profiles','trash'):
            self.header_search.grid()
        else:
            self.header_search.grid_remove()
        self.title.set(self.tr(title))
        self.create_button.configure(state='normal',text=self.tr(primary),image=icon(self.main,primary_icon,inverse=True),
                                     command=lambda:self.guard(primary_command))
        self.quick_button.configure(text=self.tr(secondary),image=icon(self.main,secondary_icon),compound='image',
                                    command=lambda:self.guard(secondary_command))
        self._nav_active(key)
        self._sync_summary()

    def mode(self, trash):
        if hasattr(self,'directory'):
            self.directory.grid_remove()
        self.proxy_area.grid_remove()
        self.page, self.trash_mode = 'profiles', trash
        self.filters.grid(row=2,column=0,sticky='ew')
        self.profile_area.grid(row=3,column=0,sticky='nsew')
        for button in [*self.profile_buttons,self.fingerprint_button,self.delete_button,self.purge_button,
                       self.more_button,self.dismiss_selection]:
            button.pack_forget()
        buttons = ([self.delete_button,self.purge_button] if trash else
                   [*self.profile_buttons,self.fingerprint_button,self.delete_button,self.more_button])
        for button in (*buttons,self.dismiss_selection):
            button.pack(side='left',padx=2)
        self._page_header('trash' if trash else 'profiles','Корзина' if trash else 'Все профили',
                          'Создать профиль','plus',self.editor,'Быстрый профиль','zap',self.quick_create)
        self.refresh()

    def _nav_active(self, key):
        for name,button in self.nav.items():
            button.configure(style='CurrentRail.TButton' if name==key else 'Rail.TButton')
            self.nav_marks[name].configure(bg=self.colors.accent if name==key else self.colors.nav)

    def show_directory(self,page):
        from .workspace_directory import Directory
        self.page=page
        for widget in (self.filters,self.actions,self.proxy_area,self.profile_area):
            widget.grid_remove()
        if hasattr(self,'directory'):
            self.directory.grid_remove()
        if page not in self.directories:
            self.directories[page] = Directory(self.main,self,page)
        self.directory = self.directories[page]
        self.directory.grid(row=3,column=0,sticky='nsew')
        groups = page=='groups'
        self._page_header(page,'Группы' if groups else 'Расширения',
                          'Создать группу' if groups else 'Открыть расширения','plus' if groups else 'puzzle',
                          self.create_folder if groups else self.directory.open,
                          'К профилям','user-round',lambda:self.mode(False))
        self.directory.refresh()

    def show_proxies(self):
        if hasattr(self,'directory'):
            self.directory.grid_remove()
        self.page='proxies'
        for widget in (self.filters,self.actions,self.profile_area):
            widget.grid_remove()
        if not hasattr(self,'proxy_library_view'):
            from .proxy_library_ui import ProxyLibraryView
            self.proxy_library_view = ProxyLibraryView(self.proxy_area,self)
            self.proxy_library_view.pack(fill='both',expand=True)
            self.proxy_table = self.proxy_library_view.table
        self.proxy_area.grid(row=3,column=0,sticky='nsew')
        self._page_header('proxies','Прокси','Добавить прокси','plus',self.proxy_library_view.open_add,
                          'Импорт прокси','upload',self.proxy_library_view.open_import)
        self.quick_button.configure(compound='left')
        self.refresh()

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

"""Endpoint assignment; passwords live only in memory and the DPAPI vault."""
from .appearance import palette
import json
import tkinter as tk
from tkinter import ttk
from .entry_edit import install_entry_editing
from .model import proxy_uri
from .proxy_check import parse_proxy
from .proxy_library import ProxyLibrary
from .ui_components import center_dialog, dialog_heading


def open_assignment(app,preferred_pid=None):
    profiles=app.store.list()
    if not profiles: raise ValueError('Сначала создайте профиль.')
    tr=getattr(app,'tr',str)
    w=tk.Toplevel(app.root); w.title(tr('Прокси профиля · авторизация')); w.configure(bg=palette(w).surface)
    w.transient(app.root)
    center_dialog(w,app.root)
    frame=ttk.Frame(w,padding=24);frame.pack(fill='both',expand=True)
    dialog_heading(frame,tr('Прокси для профиля'),'wifi')
    names=[json.loads(p['config'])['name']+' · '+p['id'][:8] for p in profiles]
    combo=ttk.Combobox(frame,values=names,state='readonly');combo.pack(fill='x');combo.current(0)
    if preferred_pid:
        combo.current(next(i for i,p in enumerate(profiles) if p['id']==preferred_pid))
    address=tk.StringVar(); username=tk.StringVar();password=tk.StringVar();use_auth=tk.BooleanVar();hint=tk.StringVar()
    library=ProxyLibrary(app.store)
    rows=library.rows()
    source=ttk.Combobox(frame,state='readonly',values=[
        tr('Ввести адрес вручную'),
        *(f"{r['id']} · {proxy_uri(r['endpoint'])}"+(' · '+', '.join(r['tags']) if r['tags'] else '') for r in rows)
    ])
    ttk.Label(frame,text=tr('Источник прокси')).pack(anchor='w',pady=(12,4))
    source.pack(fill='x');source.current(0)
    scheme=tk.StringVar(w,value='http')
    fields=ttk.Frame(frame);fields.pack(fill='x',pady=(12,0))
    ttk.Label(fields,text=tr('Протокол для адреса без схемы')).pack(side='left')
    protocol=ttk.Combobox(fields,state='readonly',textvariable=scheme,values=('http','https','socks4','socks5'),width=9)
    protocol.pack(side='right')
    ttk.Label(frame,text='URL / host:port / host:port:login:password').pack(anchor='w',pady=(8,5))
    raw=ttk.Entry(frame,textvariable=address,show='•');raw.pack(fill='x')
    authenticate=ttk.Checkbutton(frame,text=tr('Использовать логин и пароль'),variable=use_auth)
    authenticate.pack(anchor='w',pady=(8,4))
    credentials=ttk.Frame(frame);credentials.pack(fill='x')
    credentials.columnconfigure((0,1),weight=1,uniform='credential')
    for col,label in enumerate(('Логин','Пароль')):
        ttk.Label(credentials,text=tr(label)).grid(row=0,column=col,sticky='w',padx=(8 if col else 0,0))
    login=ttk.Entry(credentials,textvariable=username);login.grid(row=1,column=0,sticky='ew',pady=4)
    secret=ttk.Entry(credentials,textvariable=password,show='•');secret.grid(row=1,column=1,sticky='ew',padx=(8,0),pady=4)
    visible=tk.BooleanVar()
    def reveal():
        for field in (raw,secret):field.configure(show='' if visible.get() else '•')
    visibility=ttk.Checkbutton(frame,text=tr('Показать строку и пароль'),variable=visible,command=reveal)
    visibility.pack(anchor='w',pady=5)
    ttk.Label(frame,textvariable=hint,foreground=palette(w).muted,wraplength=630).pack(anchor='w',pady=8)
    from .proxy_settings import assignment_options
    options=assignment_options(frame,app.life.browser)
    def source_changed(_=None):
        manual=source.current()==0
        for field in (raw,login,secret,authenticate,visibility,protocol):
            field.state(['!disabled' if manual else 'disabled'])
    def load(_=None):
        cfg=json.loads(app.store.get(profiles[combo.current()]['id'])['config']);proxy=cfg['proxy']
        source.current(0);source_changed()
        scheme.set(proxy['scheme'] if proxy else 'http')
        address.set(proxy_uri(proxy) if proxy else '');username.set('');password.set('')
        managed=bool(proxy and proxy['auth']=='managed');use_auth.set(managed)
        hint.set(tr('Пароль уже сохранён. Оставьте логин и пароль пустыми, чтобы сохранить его.' if managed else 'Учётные данные шифруются Windows DPAPI. Пустой адрес включает прямое соединение.'))
    combo.bind('<<ComboboxSelected>>',load);load()
    source.bind('<<ComboboxSelected>>',source_changed)
    def read_paste():
        try:
            proxy=parse_proxy(address.get(),scheme.get())
        except ValueError:
            return
        username.set(proxy.username)
        password.set(proxy.password)
        use_auth.set(bool(proxy.username))
        address.set(proxy_uri(proxy.public()))
    install_entry_editing(raw,on_paste=read_paste)
    for field in (login,secret):install_entry_editing(field)
    def save():
        pid=profiles[combo.current()]['id'];text=address.get().strip()
        index=source.current()
        proxy=(library.credentials(rows[index-1]['id']) if index>0 else
               parse_proxy(text,scheme.get(),username.get(),password.get()) if text else None)
        keep_saved=index==0 and use_auth.get()
        app.service.assign_proxy(pid,proxy,keep_saved,**options())
        app.message.set('Прокси сохранён. Пароль зашифрован; маршрут браузера требует проверки.' if proxy and (proxy.username or use_auth.get()) else 'Настройки прокси сохранены.')
        password.set('');address.set('');w.destroy()
    footer=ttk.Frame(frame);footer.pack(side='bottom',fill='x',pady=(10,0))
    ttk.Button(footer,text=tr('Сохранить'),style='Accent.TButton',command=lambda:app.guard(save)).pack(side='right')
    ttk.Button(footer,text=tr('Отмена'),command=w.destroy).pack(side='right',padx=(0,8))
    w.bind('<Escape>',lambda _:w.destroy())
    return w

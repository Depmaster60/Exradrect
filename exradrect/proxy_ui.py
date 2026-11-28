"""Non-blocking diagnostic window. Credentials are used in memory only."""
from .appearance import palette
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from .proxy_check import ip_version, parse_proxy
from .proxy_geo import diagnose_proxy
from datetime import datetime
from .entry_edit import install_entry_editing, paste_entry


def report_text(result,tr=str):
    labels={'dns':'Имя сервера (DNS)','tcp':'Подключение TCP','proxy_tls':'Сертификат HTTPS-прокси','authentication':'Авторизация',
            'tunnel':'Туннель через прокси','target_tls':'Сертификат HTTPS','test_service':'Сервис проверки IP'}
    states={'not_run':'не выполнялось','resolved':'найдено','connected':'соединение установлено',
            'accepted':'запрос принят','not_required':'не потребовалась','rejected':'отклонена',
            'certificate_verified':'проверен','success':'успешно','failed':'ошибка'}
    errors={'dns_failed':'Не удалось найти адрес сервера. Проверьте DNS, подключение и имя хоста.',
            'connection_failed':'Соединение не установлено. Возможна блокировка сетью или недоступность сервера.',
            'timeout':'Сервер не ответил вовремя.',
            'credentials_unavailable':'Не удалось прочитать сохранённые учётные данные. Назначьте прокси заново.',
            'proxy_auth_required_or_rejected':'Прокси запросил или отклонил авторизацию.',
            'socks_credentials_rejected':'SOCKS5 отклонил логин или пароль.',
            'socks4_request_rejected':'SOCKS4 отклонил запрос. Проверьте User ID и правила сервера.',
            'socks4_ipv6_unsupported':'SOCKS4 не поддерживает IPv6-адрес назначения.',
            'socks_auth_method_rejected':'Сервер не согласовал предложенный способ авторизации.',
            'tls_certificate_rejected':'Сертификат сервиса проверки не прошёл проверку.',
            'proxy_tls_certificate_rejected':'Сертификат HTTPS-прокси не прошёл проверку.',
            'proxy_connect_rejected':'HTTP-прокси отклонил создание туннеля.',
            'socks_connect_rejected':'SOCKS5 отклонил подключение к сервису проверки.',
            'invalid_proxy':'Проверьте адрес и порт прокси.',
            'relay_unavailable':'Не удалось открыть локальный адаптер HTTPS-прокси.',
            'unsupported_scheme':'Этот протокол прокси не поддерживается.',
            'unexpected_eof':'Прокси закрыл соединение до завершения проверки.',
            'invalid_response':'Сервис проверки вернул некорректный ответ.',
            'test_service_http_error':'Сервис проверки IP вернул ошибку HTTP.'}
    lines=[tr('Проверка завершена')+': '+tr('успешно' if result.get('ok') else 'не пройдена'),result.get('proxy',''),'']
    for field,label in labels.items():
        value=result.get(field,'not_run'); lines.append(tr(label)+': '+tr(states.get(value,value)))
    address = result.get('external_ip')
    version = ip_version(address)
    label = f"{tr('Внешний IP')} (IPv{version})" if version else tr('Внешний IP')
    lines+=['',label+': '+(address or tr('не определён'))]
    if 'elapsed_ms' in result:lines.append(tr('Время запроса')+': '+str(result['elapsed_ms'])+' '+tr('мс'))
    if result.get('proxy_http_status'):lines.append('HTTP CONNECT '+str(result['proxy_http_status']))
    if result.get('service_http_status'):lines.append(tr('Сервис проверки IP')+' · HTTP '+str(result['service_http_status']))
    place=', '.join(filter(None,(result.get('country') or result.get('country_code'),result.get('region'),result.get('city'))))
    if place or result.get('geo_status'):lines.append(tr('Местоположение')+': '+(place or tr(result['geo_status'])))
    if result.get('checked_at'):lines.append(tr('Проверено')+': '+datetime.fromtimestamp(result['checked_at']).strftime('%d.%m.%Y %H:%M:%S'))
    if result.get('error_code'):
        code=result['error_code']; lines+=['',tr(errors.get(code,'Не удалось завершить проверку.'))+' ('+code+')']
    lines+=['',tr('Проверен запрос менеджера. Маршрут браузера и отсутствие утечек не проверены.')]
    return '\n'.join(lines)


def open_proxy_check(app, initial='', credentials=None):
    tr=getattr(app,'tr',str)
    w=tk.Toplevel(app.root); w.title(tr('Проверка прокси')); w.geometry('790x680'); w.minsize(690,620)
    w.configure(bg=palette(w).surface)
    frame=ttk.Frame(w,padding=22); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=tr('Проверка подключения прокси'),font=('Segoe UI',19,'bold')).pack(anchor='w')
    ttk.Label(frame,text=tr('DNS → TCP → авторизация → туннель → HTTPS → внешний IP'),foreground=palette(w).muted).pack(anchor='w',pady=(6,16))
    scheme=tk.StringVar(value='http'); address=tk.StringVar(value=initial)
    username=tk.StringVar(); password=tk.StringVar(); visible=tk.BooleanVar()
    if credentials is not None:
        username.set(credentials.username);password.set(credentials.password)
    row=ttk.Frame(frame); row.pack(fill='x')
    ttk.Combobox(row,textvariable=scheme,values=('http','https','socks4','socks5'),state='readonly',width=10).pack(side='left',padx=(0,10))
    raw=ttk.Entry(row,textvariable=address,show='•'); raw.pack(side='left',fill='x',expand=True)
    ttk.Button(row,text=tr('Вставить'),command=lambda:paste_entry(raw)).pack(side='left',padx=(8,0))
    ttk.Label(frame,text=tr('host:port или host:port:login:password; протокол можно указать в URL.'),foreground=palette(w).muted).pack(anchor='w',pady=5)
    auth=ttk.Frame(frame); auth.pack(fill='x',pady=(8,0))
    auth.columnconfigure(0,weight=1); auth.columnconfigure(1,weight=1)
    ttk.Label(auth,text=tr('Логин (если его нет в строке выше)')).grid(row=0,column=0,sticky='w')
    ttk.Label(auth,text=tr('Пароль')).grid(row=0,column=1,sticky='w',padx=(10,0))
    login=ttk.Entry(auth,textvariable=username)
    login.grid(row=1,column=0,sticky='ew',pady=5)
    secret=ttk.Entry(auth,textvariable=password,show='•'); secret.grid(row=1,column=1,sticky='ew',padx=(10,0),pady=5)
    for entry in (raw,login,secret): install_entry_editing(entry)
    def reveal():
        raw.configure(show='' if visible.get() else '•'); secret.configure(show='' if visible.get() else '•')
    ttk.Checkbutton(frame,text=tr('Показать строку и пароль'),variable=visible,command=reveal).pack(anchor='w',pady=4)
    ttk.Label(frame,text=tr('Проверка обращается к ipify через указанный прокси.\nПароли из этого окна используются только для проверки.'),
              foreground=palette(w).muted,wraplength=620).pack(anchor='w',pady=8)
    output=tk.Text(frame,height=10,bg=palette(w).panel,fg=palette(w).ink,relief='flat',font=('Consolas',10),wrap='word',state='disabled')
    output.pack(fill='both',expand=True,pady=10)
    def show(text):
        output.configure(state='normal'); output.delete('1.0','end'); output.insert('1.0',text); output.configure(state='disabled')
    busy=[False]
    def close():
        username.set(''); password.set(''); address.set(''); w.destroy()
    def start():
        if busy[0]: return
        try: proxy=parse_proxy(address.get(),scheme.get(),username.get(),password.get())
        except ValueError as error:
            messagebox.showerror(tr('Проверьте настройки'),tr(str(error)),parent=w); return
        busy[0]=True; button.configure(state='disabled'); show(tr('Проверка выполняется…\nОкно менеджера остаётся доступным.'))
        results=queue.Queue()
        def work():
            try: results.put(diagnose_proxy(proxy))
            except Exception: results.put({'ok':False,'error_code':'diagnostic_internal_error'})
        threading.Thread(target=work,daemon=True,name='proxy-diagnostic').start()
        def collect():
            if not w.winfo_exists(): return
            try: result=results.get_nowait()
            except queue.Empty:
                w.after(100,collect); return
            busy[0]=False; button.configure(state='normal')
            show(report_text(result,tr))
        w.after(100,collect)
    buttons=ttk.Frame(frame); buttons.pack(fill='x')
    button=ttk.Button(buttons,text=tr('Проверить подключение'),style='Accent.TButton',command=start); button.pack(side='left')
    def copy():
        text=output.get('1.0','end').strip()
        if text:
            w.clipboard_clear(); w.clipboard_append(text)
    ttk.Button(buttons,text=tr('Скопировать отчёт'),command=copy).pack(side='left',padx=8)
    ttk.Button(buttons,text=tr('Закрыть'),command=close).pack(side='right')
    w.protocol('WM_DELETE_WINDOW',close)
    return w

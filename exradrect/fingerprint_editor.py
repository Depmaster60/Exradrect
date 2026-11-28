"""Light fingerprint settings, supported modes and a live summary."""
import json
import secrets
import tkinter as tk
from tkinter import ttk
from .appearance import palette
from .entry_edit import install_entry_editing
from .fingerprint_controls import Segments,switch,styles
from .fingerprint_model import random_environment,user_agent
from .fingerprint_summary import summary_rows
from .native_persona import GPU_PRESETS,capabilities,gpu_choices,required


def open_editor(app):
    p=palette(app.root)
    ids=app.selected()
    if len(ids)!=1 or app.trash_mode:raise ValueError('Выберите один активный профиль.')
    pid=ids[0];app.life.idle(pid);cfg=json.loads(app.store.get(pid)['config']);env=cfg['environment']
    from .platform_win import file_version
    version=file_version(app.life.browser) if app.life.browser else 'unknown';caps=capabilities(app.life.browser)
    w=tk.Toplevel(app.root);w.title('Изменить отпечаток · '+cfg['name']);w.configure(bg=p.surface)
    width=min(980,w.winfo_screenwidth()-50);height=min(900,w.winfo_screenheight()-100)
    w.geometry(f'{width}x{height}+30+25');w.minsize(min(800,width),min(620,height));styles(w)
    controls={};w.controls=controls
    def var(key,value,boolean=False):
        item=(tk.BooleanVar if boolean else tk.StringVar)(w,value=value);controls[key]=item;return item
    enabled=var('enabled',bool(env),True);identity=[dict(env['identity']) if env.get('identity') else None]
    seed=[env.get('privacy_seed',secrets.token_hex(16))]
    platform=var('platform',env.get('identity',{}).get('platform','Штатная'))
    timezone_mode=var('timezone_mode',env.get('timezone_mode','manual' if env.get('timezone') else 'proxy' if cfg['proxy'] else 'device'))
    languages_mode=var('languages_mode',env.get('languages_mode','manual' if env.get('languages') else 'device'))
    geo_mode=var('geolocation_mode',env.get('geolocation_mode','manual' if env.get('geolocation') else 'device'))
    geo_permission=var('geolocation_permission',env.get('geolocation_permission','system'))
    ui_mode=var('ui_language_mode','manual' if env.get('ui_language') else env.get('ui_language_mode','language'))
    webrtc=var('webrtc',env.get('webrtc','protected'));webgpu=var('webgpu_mode',env.get('webgpu_mode','webgl'))
    cpu_mode=var('cpu_mode','cpu' in env,True);memory_mode=var('memory_mode','device_memory' in env,True)
    screen_mode=var('screen_mode','screen' in env,True);gpu_mode=var('gpu_mode','gpu' in env,True)
    gpu_key=var('gpu',env.get('gpu','intel_iris_xe'));vendor=var('vendor',GPU_PRESETS[gpu_key.get()]['vendor'])
    renderer=var('renderer',GPU_PRESETS[gpu_key.get()]['renderer'])
    canvas=var('canvas_noise',env.get('canvas_noise',False),True);audio=var('audio_noise',env.get('audio_noise',False),True)
    fonts=var('font_policy',env.get('font_policy')=='windows-core',True);voices=var('voices','voice_language' in env,True)
    media=var('media',env.get('media')=='synthetic',True)
    dnt=var('dnt',('on' if env['dnt'] else 'off') if 'dnt' in env else 'default')
    acceleration=var('acceleration','off' if env.get('hardware_acceleration') is False else 'default')
    fields={};meta={};status=var('status','Изменения применятся после сохранения и нового запуска профиля.')
    ua=var('ua','');bulk=[True]
    header=tk.Frame(w,bg=p.surface,padx=24,pady=16);header.pack(fill='x')
    tk.Label(header,text='Изменить отпечаток',font=('Segoe UI',17,'bold'),bg=p.surface,fg=p.ink).pack(side='left')
    tk.Button(header,text='×',command=w.destroy,bg=p.surface,fg=p.muted,bd=0,font=('Segoe UI',22),cursor='hand2').pack(side='right')
    tk.Frame(w,bg=p.line,height=1).pack(fill='x')
    footer=tk.Frame(w,bg=p.surface,padx=24,pady=12);footer.pack(side='bottom',fill='x')
    tk.Frame(w,bg=p.line,height=1).pack(side='bottom',fill='x')
    ttk.Button(footer,text='Сохранить отпечаток',style='Accent.TButton',command=lambda:app.guard(save)).pack(side='right')
    ttk.Button(footer,text='Отмена',style='FpLight.TButton',command=w.destroy).pack(side='right',padx=8)
    ttk.Button(footer,text='Штатная среда',style='FpLight.TButton',command=lambda:enabled.set(False)).pack(side='right',padx=8)
    tk.Label(footer,textvariable=status,bg=p.surface,fg=p.muted,font=('Segoe UI',9),wraplength=330,justify='left').pack(side='left')
    notebook=ttk.Notebook(w,style='FpLight.TNotebook');notebook.pack(fill='both',expand=True,padx=18)
    def page(title):
        outer=tk.Frame(notebook,bg=p.surface);notebook.add(outer,text=title)
        viewport=tk.Canvas(outer,bg=p.surface,highlightthickness=0);scroll=ttk.Scrollbar(outer,command=viewport.yview)
        scroll.pack(side='right',fill='y');viewport.pack(side='left',fill='both',expand=True);viewport.configure(yscrollcommand=scroll.set)
        content=tk.Frame(viewport,bg=p.surface,padx=12,pady=18);window=viewport.create_window(0,0,window=content,anchor='nw')
        content.bind('<Configure>',lambda _:viewport.configure(scrollregion=viewport.bbox('all')))
        viewport.bind('<Configure>',lambda event:viewport.itemconfigure(window,width=event.width))
        def wheel(event):
            if event.delta:viewport.yview_scroll(-int(event.delta/120) if abs(event.delta)>=120 else (-1 if event.delta>0 else 1),'units')
            return 'break'
        def attach(parent):
            for child in parent.winfo_children():
                if child.winfo_class() not in ('TCombobox','Text'):child.bind('<MouseWheel>',wheel,add='+')
                attach(child)
        viewport.bind('<MouseWheel>',wheel);return content,attach
    form,bind_form=page('Расширенные');basic,bind_basic=page('Основное');summary,bind_summary=page('Сводка')
    def row(parent,title):
        frame=tk.Frame(parent,bg=p.surface);frame.pack(fill='x',pady=(0,19))
        tk.Label(frame,text=title,bg=p.surface,fg=p.ink,font=('Segoe UI',10),anchor='e',justify='right',wraplength=145,width=18).pack(side='left',anchor='n',padx=(0,18),pady=8)
        body=tk.Frame(frame,bg=p.surface);body.pack(side='left',fill='x',expand=True);return body
    def note(parent,text):
        tk.Label(parent,text=text,bg=parent.cget('bg'),fg=p.muted,font=('Segoe UI',9),wraplength=620,justify='left',anchor='w').pack(fill='x',pady=(5,0))
    def entry(parent,key,value,group=fields):
        item=var(key,value);group[key]=item
        field=ttk.Entry(parent,textvariable=item,style='FpLight.TEntry');field.pack(fill='x',pady=3);install_entry_editing(field);return field
    def combo(parent,item,values):
        field=ttk.Combobox(parent,textvariable=item,values=values,state='readonly',style='FpLight.TCombobox');field.pack(fill='x',pady=3);return field
    def segment(parent,item,options):
        group=Segments(parent,item,options);group.pack(anchor='w',pady=2);return group
    def details(parent,item,want):
        panel=tk.Frame(parent,bg=p.panel,padx=14,pady=10)
        def update(*_):
            if not panel.winfo_exists():return
            if item.get()==want:panel.pack(fill='x',pady=(8,0))
            else:panel.pack_forget()
        item.trace_add('write',update);update();return panel
    body=row(form,'Номер профиля')
    tk.Label(body,text=pid[:8],bg=p.selected,fg=p.accent,padx=12,pady=7,font=('Segoe UI',10,'bold')).pack(side='left')
    tk.Label(body,text=cfg['name'],bg=p.surface,fg=p.muted,font=('Segoe UI',10)).pack(side='left',padx=14)
    body=row(form,'Браузер');tk.Label(body,text='◉  Extrad',bg=p.inset,fg=p.accent,font=('Segoe UI',11),padx=14,pady=8,relief='solid',bd=1).pack(anchor='w')
    note(body,'Ядро Chromium '+version+' · проверено возможностей: '+str(len(caps)))
    body=row(form,'Система')
    segment(body,platform,[('Windows 10','Windows 10'),('Windows 11','Windows 11')])
    body=row(form,'User Agent');agentrow=tk.Frame(body,bg=p.surface);agentrow.pack(fill='x')
    ttk.Entry(agentrow,textvariable=ua,state='readonly',style='FpLight.TEntry').pack(side='left',fill='x',expand=True)
    def copy_ua():w.clipboard_clear();w.clipboard_append(ua.get())
    ttk.Button(agentrow,text='⧉',style='FpLight.TButton',command=copy_ua).pack(side='left',padx=4)
    ttk.Button(agentrow,text='⟳',style='FpLight.TButton',command=lambda:app.guard(randomize)).pack(side='left')
    note(body,'Версия User-Agent соответствует ядру. Windows 10/11 выбираются выше.')
    body=row(form,'WebRTC')
    modes = [
        ('protected','Переадресация'),
        ('spoof','Подмена'),
        ('real','Реальный'),
        ('disabled','Отключить'),
        ('socks5_udp','Прокси UDP')]
    options = []
    for mode, label in modes:
        if required({'webrtc':mode}) - caps:
            options.append((mode,label,'Для выбранного ядра проверка этого режима ещё не пройдена.'))
        elif mode=='socks5_udp' and (cfg.get('proxy') or {}).get('scheme')!='socks5':
            options.append((mode,label,'Сначала назначьте профилю SOCKS5-прокси с поддержкой UDP.'))
        else:
            options.append((mode,label))
    webrtc_group=Segments(body,webrtc,options,tooltips={
            'spoof':'Маскирует сообщаемые адреса ICE, SDP и статистики выходным IP подключения/прокси. Прямой UDP запрещён. Не создаёт UDP-маршрут; соединения WebRTC могут не работать.',
            'disabled':'Запрещает создание RTCPeerConnection в ядре для этого профиля, включая iframe. Требует проверенной новой сборки.',
            'protected':'Запрещает прямой UDP для предотвращения утечки IP. WebRTC может использовать поддерживаемое соединение через прокси. Это прежний режим «Без прямого UDP»; Google Forwarding не реализован, IP прокси в STUN не гарантируется.',
            'real':'Использовать реальные сетевые интерфейсы устройства. Прямой UDP разрешён: сайт может увидеть IP текущего подключения или VPN.',
            'socks5_udp':'Передавать UDP-трафик WebRTC через SOCKS5 UDP ASSOCIATE. Требуется поддержка UDP сервером прокси и нашим ядром. Прямого UDP нет; при отказе прокси запуск остановится.'})
    webrtc_group.pack(anchor='w',pady=2);controls['webrtc_buttons']=webrtc_group.buttons
    note(body,'«Переадресация» блокирует прямой UDP. Наведите указатель на недоступный режим, чтобы узнать причину.')
    def bind_to_proxy():
        enabled.set(True)
        timezone_mode.set('proxy');geo_mode.set('proxy');languages_mode.set('proxy');ui_mode.set('language')
        webrtc.set('protected')
        status.set('По выходному IP; WebRTC без прямого UDP. Нажмите «Сохранить отпечаток».')
    ttk.Button(body,text='Связать локализацию с IP прокси / VPN',style='FpLight.TButton',command=bind_to_proxy).pack(anchor='w',pady=(8,0))
    controls['bind_to_proxy']=bind_to_proxy
    body=row(form,'Часовой пояс');segment(body,timezone_mode,[('proxy','На основе IP'),('device','Реальный'),('manual','Настроить')])
    panel=details(body,timezone_mode,'manual');entry(panel,'timezone',env.get('timezone','Europe/Tallinn'))
    note(body,'По выходному IP перед запуском: назначенный прокси, а без него — системное подключение/VPN. При ошибке запуск остановится.')
    body=row(form,'Геолокация');segment(body,geo_mode,[('proxy','На основе IP'),('manual','Настроить'),('device','Реальная'),('blocked','Блокировать')])
    panel=details(body,geo_mode,'manual')
    for key,text,default in [('latitude','Широта',0),('longitude','Долгота',0),('accuracy','Точность, м',100)]:
        tk.Label(panel,text=text,bg=p.panel,fg=p.muted,anchor='w').pack(fill='x');entry(panel,key,str(env.get('geolocation',{}).get(key,default)))
    segment(body,geo_permission,[('system','Как в браузере'),('ask','Спрашивать'),('allow','Всегда разрешать')])
    note(body,'Координаты IP приблизительные. «Блокировать» имеет приоритет над разрешением.')
    body=row(form,'Язык');segment(body,languages_mode,[('proxy','На основе IP'),('device','Реальный'),('manual','Настроить')])
    panel=details(body,languages_mode,'manual');entry(panel,'languages',','.join(env.get('languages',['ru-RU','ru','en-US','en'])))
    note(body,'По стране выходного IP: назначенный прокси, а без него — системное подключение/VPN. Ручные значения сохраняются.')
    body=row(form,'Язык интерфейса');segment(body,ui_mode,[('language','На основе языка'),('device','Реальный'),('manual','Настроить')])
    panel=details(body,ui_mode,'manual');entry(panel,'ui_language',env.get('ui_language','ru'))
    body=row(form,'Разрешение экрана');segment(body,screen_mode,[(False,'Реальное'),(True,'Настроить')])
    panel=details(body,screen_mode,True)
    for key,text,default in [('width','Ширина',1920),('height','Высота',1080),('scale','DPR',1)]:
        tk.Label(panel,text=text,bg=p.panel,fg=p.muted,anchor='w').pack(fill='x');entry(panel,key,str(env.get('screen',{}).get(key,default)))
    body=row(form,'Шрифты');segment(body,fonts,[(False,'По умолчанию'),(True,'Настроить')])
    panel=details(body,fonts,True);note(panel,'Windows core: нативное ограничение локальных семейств. Загружаемые веб-шрифты сохраняются; индивидуальный список пока не поддерживается.')
    body=row(form,'Шум оборудования');toggles=tk.Frame(body,bg=p.surface);toggles.pack(fill='x')
    for index,(key,text,item,reason) in enumerate([
        ('canvas_toggle','Canvas',canvas,None),('webgl_image','WebGL Image',var('unsupported_webgl',False,True),'Шум WebGL readPixels не реализован.'),('audio_toggle','AudioContext (offline)',audio,None),
        ('media_toggle','Медиа-устройства',media,None),('client_rects','ClientRects',var('unsupported_rects',False,True),'Нативный шум ClientRects не реализован.'),('voices_toggle','SpeechVoices',voices,None)]):
        widget=switch(toggles,text,item,reason);widget.grid(row=index//3,column=index%3,sticky='w',padx=(0,15));controls[key]=widget
    note(body,'Canvas: RGBA8/PNG. Аудио: offline-буфер. Медиа: тестовые камера/микрофон. Голоса: фильтр установленных голосов.')
    panel=details(body,voices,True);tk.Label(panel,text='Язык голоса (ru, en и т. п.)',bg=p.panel,fg=p.muted).pack(anchor='w');entry(panel,'voice_language',env.get('voice_language','ru'))
    body=row(form,'WebGL метаданные');segment(body,gpu_mode,[(False,'Реальный'),(True,'Настроить')])
    panel=details(body,gpu_mode,True);tk.Label(panel,text='Вендор',bg=p.panel,fg=p.ink,anchor='w').pack(fill='x')
    vendor_combo=combo(panel,vendor,list(dict.fromkeys(item['vendor'] for _,item in gpu_choices(platform=platform.get()))))
    tk.Label(panel,text='Рендерер',bg=p.panel,fg=p.ink,anchor='w').pack(fill='x');renderer_combo=combo(panel,renderer,[item['renderer'] for item in GPU_PRESETS.values()])
    note(body,'Каталог метаданных GPU для Windows. Пиксели, лимиты и производительность определяет физический GPU.')
    body=row(form,'WebGPU');segment(body,webgpu,[('webgl','На основе WebGL'),('real','Реальный'),('disabled','Отключить')])
    note(body,'«На основе WebGL» берёт вендора и описание из выбранной модели GPU.')
    body=row(form,'CPU');segment(body,cpu_mode,[(False,'Реальный'),(True,'Настроить')]);panel=details(body,cpu_mode,True)
    cpu=var('cpu',str(env.get('cpu',4)));fields['cpu']=cpu;cpu_combo=combo(panel,cpu,[str(n) for n in (2,4,6,8,12,16,24,32)])
    body=row(form,'RAM');segment(body,memory_mode,[(False,'Реальная'),(True,'Настроить')]);panel=details(body,memory_mode,True)
    memory=var('memory',str(env.get('device_memory',8)));fields['memory']=memory;memory_combo=combo(panel,memory,['2','4','8','16','32'])
    device_modes = {}
    device_values = {}
    for key, title, hint in (
        ('device_name', 'Имя устройства', 'Имя в карточке профиля, например WORKSTATION-01.'),
        ('mac_address', 'MAC-адрес', 'Адрес в карточке профиля, например 02:1A:2B:3C:4D:5E.'),
    ):
        body = row(form, title)
        value = cfg.get(key, '')
        mode = var(key + '_manual', bool(value), True)
        device_modes[key] = mode
        segment(body, mode, [(False, 'Выключено'), (True, 'Вручную')])
        panel = details(body, mode, True)
        entry(panel, key, value, device_values)
        note(panel, hint)
    body=row(form,'Do Not Track');segment(body,dnt,[('default','По умолчанию'),('on','Включить'),('off','Выключить')])
    body=row(form,'Защита от сканирования портов');item=var('ports','system')
    segment(body,item,[('system','Системная'),('on','Включить','Отдельный фильтр портов не реализован.'),('off','Выключить','Отдельный фильтр портов не реализован.')]);note(body,'Отдельный список портов пока не настраивается.')
    body=row(form,'Аппаратное ускорение');segment(body,acceleration,[('default','По умолчанию'),('on','Включить','Принудительное включение не реализовано; доступность зависит от драйвера.'),('off','Выключить')]);note(body,'Отключение может ограничить WebGL/WebGPU.')
    body=row(form,'Отключить функции TLS');item=var('tls','normal');segment(body,item,[('custom','Включить','Настройка TLS fingerprint не реализована.'),('normal','Выключить')]);note(body,'Штатный TLS Chromium с проверкой сертификатов.')
    body=row(form,'Аргументы запуска');arguments=tk.Text(body,height=4,bg=p.surface,fg=p.ink,insertbackground=p.ink,font=('Consolas',10),relief='solid',bd=1,padx=10,pady=8)
    arguments.pack(fill='x');arguments.insert('1.0','\n'.join(env.get('extra_args',[])));install_entry_editing(arguments)
    note(body,'По одному в строке: --disable-notifications, --mute-audio, --hide-scrollbars, --blink-settings=imagesEnabled=false. Прокси и отладочные флаги здесь не принимаются.')
    body=row(form,'Проверка ядра');note(body,'Проверено: '+(', '.join(sorted(caps)) if caps else 'нативные режимы требуют приёмки ядра.'))
    for key,title in [('name','Название профиля'),('label','Статус'),('tags','Теги'),('folder','Папка'),('description','Заметки')]:entry(row(basic,title),key,', '.join(cfg[key]) if key=='tags' else cfg[key],meta)
    body=row(basic,'Стартовые страницы');pages=tk.Text(body,height=4,font=('Segoe UI',10),relief='solid',bd=1,bg=p.surface,fg=p.ink,padx=10,pady=8);pages.pack(fill='x');pages.insert('1.0','\n'.join(cfg['start_pages']));install_entry_editing(pages)
    body=row(basic,'Прокси');ttk.Button(body,text='Настроить прокси и авторизацию',style='FpLight.TButton',command=lambda:app.guard(lambda:app.assign_proxy(pid))).pack(anchor='w');note(body,'Пароль хранится отдельно в DPAPI. Изменения прокси из другого окна сохраняются.')
    switch(row(basic,'Настройки'),'Применять индивидуальные настройки',enabled).pack(anchor='w')
    ttk.Button(summary,text='◉ НОВЫЙ ОТПЕЧАТОК',style='FpLight.TButton',command=lambda:app.guard(randomize)).pack(anchor='e',pady=8)
    summary_values=tk.Frame(summary,bg=p.surface);summary_values.pack(fill='both',expand=True)
    def collect():
        if not enabled.get():return {}
        data={}
        if platform.get()!='Штатная':
            if identity[0] is None:identity[0]=random_environment(version)['identity']
            data['identity']={**identity[0],'platform':platform.get()}
        if timezone_mode.get()=='manual':data['timezone']=fields['timezone'].get().strip()
        else:data['timezone_mode']=timezone_mode.get()
        if languages_mode.get()=='manual':data['languages']=[v.strip() for v in fields['languages'].get().split(',') if v.strip()]
        else:data['languages_mode']=languages_mode.get()
        if ui_mode.get()=='manual':data['ui_language']=fields['ui_language'].get().strip()
        elif ui_mode.get()=='device':data['ui_language_mode']='device'
        if geo_mode.get()=='manual':data['geolocation']={key:float(fields[key].get()) for key in ('latitude','longitude','accuracy')}
        else:data['geolocation_mode']=geo_mode.get()
        if geo_mode.get()!='blocked' and geo_permission.get()!='system':data['geolocation_permission']=geo_permission.get()
        if webrtc.get()!='protected':data['webrtc']=webrtc.get()
        if cpu_mode.get():data['cpu']=int(cpu.get())
        if memory_mode.get():data['device_memory']=int(memory.get())
        if gpu_mode.get():data['gpu']=gpu_key.get()
        if webgpu.get()!='webgl':data['webgpu_mode']=webgpu.get()
        if screen_mode.get():data['screen']={key:(float if key=='scale' else int)(fields[key].get()) for key in ('width','height','scale')}
        if fonts.get():data['font_policy']='windows-core'
        if canvas.get():data['canvas_noise']=True
        if audio.get():data['audio_noise']=True
        if media.get():data['media']='synthetic'
        if voices.get():data['voice_language']=fields['voice_language'].get().strip()
        if canvas.get() or audio.get() or voices.get():data['privacy_seed']=seed[0]
        if dnt.get()!='default':data['dnt']=dnt.get()=='on'
        if acceleration.get()=='off':data['hardware_acceleration']=False
        extra=[line.strip() for line in arguments.get('1.0','end').splitlines() if line.strip()]
        if extra:data['extra_args']=extra
        return data
    def constrain(*_):
        options=gpu_choices(vendor.get(),platform.get())
        if not options:return
        renderer_combo.configure(values=[item['renderer'] for _,item in options])
        selected=next(((key,item) for key,item in options if item['renderer']==renderer.get()),options[0])
        if gpu_key.get()!=selected[0]:gpu_key.set(selected[0])
        if renderer.get()!=selected[1]['renderer']:renderer.set(selected[1]['renderer'])
        item=selected[1] if gpu_mode.get() else None
        allowed_cpu=item['cpu'] if item else [2,4,6,8,12,16,24,32];allowed_memory=item['memory'] if item else [2,4,8,16,32]
        cpu_combo.configure(values=[str(n) for n in allowed_cpu]);memory_combo.configure(values=[str(n) for n in allowed_memory])
        if item and cpu_mode.get() and cpu.get() not in [str(n) for n in allowed_cpu]:cpu.set(str(allowed_cpu[0]))
        if item and memory_mode.get() and memory.get() not in [str(n) for n in allowed_memory]:memory.set(str(allowed_memory[0]))
    for item in (vendor,renderer,gpu_mode,cpu_mode,memory_mode):item.trace_add('write',constrain)
    def randomize():
        bulk[0]=True
        try:
            generated=random_environment(version,native=True,emulate_screen=screen_mode.get(),emulate_gpu=True)
            if platform.get()!='Штатная':generated['identity']['platform']=platform.get()
            identity[0]=generated['identity'];platform.set(identity[0]['platform']);seed[0]=secrets.token_hex(16);cpu_mode.set(True);cpu.set(str(generated['cpu']));enabled.set(True)
            if 'gpu' in generated:
                gpu_mode.set(True)
                item=GPU_PRESETS[generated['gpu']];vendor.set(item['vendor']);renderer.set(item['renderer']);gpu_key.set(generated['gpu'])
            cpu.set(str(generated['cpu']));memory_mode.set(True);memory.set(str(generated['device_memory']))
            if 'screen' in generated:
                for key,value in generated['screen'].items():fields[key].set(str(value))
            dnt.set('default' if 'dnt' not in generated else 'on' if generated['dnt'] else 'off');constrain()
        finally:bulk[0]=False
        render()
    def draft():
        current=json.loads(app.store.get(pid)['config'])
        for key,item in meta.items():current[key]=[v.strip() for v in item.get().split(',') if v.strip()] if key=='tags' else item.get()
        for key, mode in device_modes.items():
            original = cfg.get(key, '')
            value = device_values[key].get().strip() if mode.get() else ''
            if value != original:
                current[key] = value
        return current
    def render(*_):
        if bulk[0] or not w.winfo_exists():return
        try:
            data=collect();current=draft();ua.set(user_agent(data['identity']) if data.get('identity') else 'Штатный User-Agent Chromium')
            for child in summary_values.winfo_children():child.destroy()
            from .observations import latest
            observation=latest(app.store,pid,cfg) if data==env and current==cfg else None
            for index,(title,value) in enumerate(summary_rows(pid,current,data,observation)):
                tk.Label(summary_values,text=title,bg=p.surface,fg=p.ink,font=('Segoe UI',10,'bold'),anchor='nw',wraplength=170).grid(row=index,column=0,sticky='nw',padx=(10,24),pady=8)
                tk.Label(summary_values,text=value,bg=p.surface,fg=p.muted,font=('Segoe UI',10),anchor='nw',justify='left',wraplength=570).grid(row=index,column=1,sticky='nw',pady=8)
            status.set('Настройки применятся после сохранения и нового запуска профиля.')
        except (ValueError,tk.TclError,KeyError):status.set('Проверьте введённые значения.')
    def save():
        from .environment import validate_environment
        data=validate_environment(collect());current=json.loads(app.store.get(pid)['config'])
        if current['environment']!=env:raise ValueError('Отпечаток изменён в другом окне. Откройте редактор заново.')
        for key, title in (('device_name', 'имя устройства'), ('mac_address', 'MAC-адрес')):
            if device_modes[key].get() and not device_values[key].get().strip():
                raise ValueError('Введите ' + title + ' или выберите «Выключено».')
        updated=draft()
        for key in meta:
            original=', '.join(cfg[key]) if key=='tags' else cfg[key]
            if meta[key].get()==original:updated[key]=current[key]
        new_pages=[line.strip() for line in pages.get('1.0','end').splitlines() if line.strip()]
        if new_pages!=cfg['start_pages']:updated['start_pages']=new_pages
        updated['environment']=data;app.service.edit_draft(pid,cfg,updated);app.message.set('Отпечаток сохранён. Настройки применятся при следующем запуске.');w.destroy()
    controls.update(save=save,randomize=randomize,arguments=arguments,constrain=constrain,vendor_combo=vendor_combo,renderer_combo=renderer_combo)
    def edited(name,*_):
        if bulk[0]:return
        if name!=str(enabled) and not enabled.get():enabled.set(True)
        render()
    variables=[enabled,platform,timezone_mode,languages_mode,geo_mode,geo_permission,ui_mode,webrtc,webgpu,cpu_mode,memory_mode,screen_mode,gpu_mode,gpu_key,vendor,renderer,cpu,memory,canvas,audio,fonts,voices,media,dnt,acceleration,*fields.values(),*meta.values()]
    seen=set()
    for item in variables:
        if str(item) not in seen:item.trace_add('write',edited);seen.add(str(item))
    for item in (*device_modes.values(), *device_values.values()):
        item.trace_add('write', render)
    def arguments_edited(_):
        if arguments.edit_modified():
            arguments.edit_modified(False);edited(str(arguments))
    arguments.edit_modified(False);arguments.bind('<<Modified>>',arguments_edited)
    bulk[0]=False;constrain();render();bind_form(form);bind_basic(basic);bind_summary(summary)
    return w

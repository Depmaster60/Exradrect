"""Compact profile summary: requested values versus observed native surfaces."""
from .model import proxy_uri
from .fingerprint_model import user_agent
from .observations import latest


def summary_rows(pid,cfg,environment,observation=None):
    env=environment;observed=(observation or {}).get('observed',{})
    clock=observed.get('clock') or {};offset=clock.get('offset_minutes')
    offset_text=('UTC'+('+' if offset<=0 else '-')+f'{abs(offset)//60:02d}:{abs(offset)%60:02d}') if type(offset) is int else 'Ещё не измерено'
    identity=env.get('identity');screen=env.get('screen');gpu=observed.get('webgl') or {}
    system=observed.get('gpuSystem') or {};health=observed.get('webglHealth') or {}
    webgl_problems=[api for api,value in health.items() if not isinstance(value,dict) or not value.get('available') or value.get('error')!=0 or value.get('context_lost') or not value.get('clear_read_ok')]
    from .native_persona import GPU_PRESETS
    chosen_gpu=GPU_PRESETS.get(env.get('gpu',''))
    cpu=env.get('cpu',observed.get('cpu'));memory=observed.get('memory');proxy=cfg['proxy']
    return [
        ('ID',pid),('Название',cfg['name']),('Статус',cfg['label'] or 'Без статуса'),('Теги',', '.join(cfg['tags']) or '—'),
        ('Платформа',identity['platform']+' · эмуляция' if identity else 'Штатная ОС'),
        ('UserAgent',user_agent(identity) if identity else observed.get('ua','Штатный · ещё не измерен')),
        ('Прокси',proxy_uri(proxy)+(' · авторизация' if proxy['auth']=='managed' else '') if proxy else 'Без прокси'),
        ('WebRTC','Подмена адресов API · прямой UDP запрещён' if env.get('webrtc')=='spoof' else 'Отключён · создание PeerConnection запрещено' if env.get('webrtc')=='disabled' else 'SOCKS5 UDP · реальные srflx · настройка ядра' if env.get('webrtc')=='socks5_udp' else 'Реальный · прямой UDP разрешён' if env.get('webrtc')=='real' else 'Переадресация · без прямого UDP'),
        ('Canvas','Стабильный RGBA8 шум · настройка ядра' if env.get('canvas_noise') else 'Реальный'),('WebGL','Реальный'),
        ('WebGL инфо',(chosen_gpu['vendor']+' '+chosen_gpu['renderer']+' · настройка ядра') if chosen_gpu else gpu.get('vendor','')+' '+gpu.get('renderer','') if gpu else 'Реальный · ещё не измерен'),
        ('Фактический GPU',system.get('renderer') or 'Ещё не измерен'),
        ('WebGL API',('; '.join(webgl_problems) if webgl_problems else 'Шейдеры и отрисовка без ошибок' if all('draw_read_ok' in value for value in health.values()) else 'Чтение пикселей без ошибок · шейдеры ещё не проверены') if health else 'Ещё не измерен'),
        ('WebGPU','Отключён' if env.get('webgpu_mode')=='disabled' else chosen_gpu['description']+' · настройка инфо ядра' if chosen_gpu and env.get('webgpu_mode','webgl')=='webgl' else 'Реальный'),('Client Hints','Windows x86-64 · настройка ядра' if identity else 'Штатные'),
        ('Client Rects','Реальные'),('Часовой пояс',('Авто по IP прокси' if proxy else 'Авто по IP подключения/VPN') if env.get('timezone_mode')=='proxy' else 'С устройства' if env.get('timezone_mode')=='device' else env.get('timezone','С устройства')),
        ('Язык',('Авто по IP прокси' if proxy else 'Авто по IP подключения/VPN') if env.get('languages_mode')=='proxy' else ', '.join(env['languages']) if env.get('languages') else 'С устройства'),
        ('Язык интерфейса',env.get('ui_language','С устройства' if env.get('ui_language_mode')=='device' else 'На основе языка')),
        ('Intl locale',observed.get('locale','Ещё не измерена')),
        ('Время JavaScript',clock.get('local','Ещё не измерено')),
        ('Смещение UTC',offset_text),
        ('Геолокация','Заблокирована' if env.get('geolocation_mode')=='blocked' else ('Авто по IP прокси' if proxy else 'Авто по IP подключения/VPN') if env.get('geolocation_mode')=='proxy' else f"{env['geolocation']['latitude']}, {env['geolocation']['longitude']} ±{env['geolocation']['accuracy']} м" if env.get('geolocation') else 'Разрешения Chromium · без эмуляции'),
        ('Процессор',str(cpu)+' потоков'+(' · запрошено' if 'cpu' in env else ' · измерено') if cpu else 'Реальный · ещё не измерен'),
        ('Архитектура CPU','x86-64 · эмуляция UA-CH' if identity else 'Реальная'),
        ('Память',str(env['device_memory'])+' ГБ · настройка ядра' if 'device_memory' in env else str(memory)+' ГБ · реальная' if memory is not None else 'Реальная · ещё не измерена'),
        ('MAC-адрес',cfg.get('mac_address') or 'Выключено'),('Имя устройства',cfg.get('device_name') or 'Выключено'),('Аудио','Offline: шум по seed · настройка ядра' if env.get('audio_noise') else 'Реальное'),
        ('Экран',f"{screen['width']} × {screen['height']} · DPR {screen['scale']}" if screen else 'Реальный'),
        ('Медиа / камера','Синтетические тестовые устройства' if env.get('media')=='synthetic' else 'Реальные · без подмены'),
        ('Voices','Один установленный голос · '+env['voice_language'] if 'voice_language' in env else 'Реальные'),
        ('Шрифты','Локальные: Windows core · настройка ядра' if env.get('font_policy') else 'Реальные'),
        ('Do Not Track',('Вкл' if env['dnt'] else 'Выкл') if 'dnt' in env else 'Штатный'),
    ]


def build_summary(parent,app,pid,cfg,on_random):
    import tkinter as tk
    panel=tk.Frame(parent,bg='#292929',width=350);panel.pack(side='right',fill='y');panel.pack_propagate(False)
    header=tk.Frame(panel,bg='#292929');header.pack(fill='x',padx=20,pady=(20,12))
    tk.Label(header,text='СВОДКА',font=('Segoe UI',12,'bold'),fg='white',bg='#292929').pack(side='left')
    tk.Button(header,text='◉ НОВЫЙ ОТПЕЧАТОК',font=('Segoe UI',9,'bold'),fg='#28a0ff',bg='#292929',
              activebackground='#353535',activeforeground='#68bcff',bd=0,command=lambda:app.guard(on_random)).pack(side='right')
    tk.Label(panel,text='Сохранённые / выбранные параметры',font=('Segoe UI',9),fg='#949eaa',bg='#292929').pack(anchor='w',padx=20,pady=(0,12))
    canvas=tk.Canvas(panel,bg='#292929',highlightthickness=0)
    from tkinter import ttk
    scroll=ttk.Scrollbar(panel,orient='vertical',command=canvas.yview);scroll.pack(side='right',fill='y')
    canvas.pack(side='left',fill='both',expand=True)
    canvas.configure(yscrollcommand=scroll.set)
    rows=tk.Frame(canvas,bg='#292929');window=canvas.create_window((0,0),window=rows,anchor='nw')
    rows.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',lambda event:canvas.itemconfigure(window,width=event.width))
    def wheel(event):
        if event.delta:canvas.yview_scroll(-1 if event.delta>0 else 1,'units')
        return 'break'
    canvas.bind('<MouseWheel>',wheel);rows.bind('<MouseWheel>',wheel)
    def render(environment,draft=None):
        for child in rows.winfo_children():child.destroy()
        current=draft or cfg
        observation=latest(app.store,pid,cfg) if environment==cfg['environment'] and current==cfg else None
        values=summary_rows(pid,current,environment,observation)
        for index,(name,value) in enumerate(values):
            tk.Label(rows,text=name,font=('Segoe UI',9,'bold'),fg='white',bg='#292929',anchor='nw',wraplength=105).grid(row=index,column=0,sticky='nw',padx=(20,10),pady=9)
            tk.Label(rows,text=value,font=('Segoe UI',9),fg='#a7afb9',bg='#292929',anchor='nw',justify='left',wraplength=188).grid(row=index,column=1,sticky='nw',padx=(0,8),pady=9)
        for child in rows.winfo_children():child.bind('<MouseWheel>',wheel)
        note='Наблюдения из вкладки сохранены. Workers и сетевые заголовки не подтверждены.' if observation else 'Фактические значения ещё не измерены для этой конфигурации.'
        if observation:
            mismatches=[item['field'] for item in observation.get('checks',[]) if not item['matches']]
            if mismatches:note='Обнаружены отличия: '+', '.join(mismatches)+'. '+note
        tk.Label(rows,text=note,fg='#e1ae68',bg='#292929',wraplength=300,justify='left',font=('Segoe UI',9)).grid(row=len(summary_rows(pid,cfg,environment)),column=0,columnspan=2,padx=20,pady=20,sticky='w')
    return render

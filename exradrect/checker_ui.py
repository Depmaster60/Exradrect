"""Open public diagnostics in the selected running profile; never invent scores."""
import json
import time
import tkinter as tk
from tkinter import ttk
from .archives import atomic_write
from .model import valid_id
from .observations import digest

CHECKERS=(
    ('Pixelscan','https://pixelscan.net/'),('Whoer','https://whoer.net/'),
    ('BrowserLeaks · IP','https://browserleaks.com/ip'),('BrowserLeaks · WebRTC','https://browserleaks.com/webrtc'),
    ('BrowserLeaks · Fonts','https://browserleaks.com/fonts'),('BrowserLeaks · Canvas','https://browserleaks.com/canvas'),
    ('BrowserLeaks · TLS','https://browserleaks.com/tls'),('AmIUnique','https://amiunique.org/'),
    ('BrowserLeaks · JavaScript','https://browserleaks.com/javascript'),('BrowserLeaks · WebGL','https://browserleaks.com/webgl'),
    ('BrowserLeaks · WebGPU','https://browserleaks.com/webgpu'),('BrowserLeaks · Client Hints','https://browserleaks.com/client-hints'),
    ('BrowserLeaks · DNS','https://browserleaks.com/dns'),
    ('Fake Vision','https://fv.pro/'),('LeaksRadar','https://leaksradar.com/'),
    ('Robinlinus / Webkay','https://webkay.robinlinus.com/'),('Cover Your Tracks','https://coveryourtracks.eff.org/'),
    ('CreepJS','https://abrahamjuliot.github.io/creepjs/'),('Device Info','https://www.deviceinfo.me/'),
)


def request_checks(app,pid,names):
    valid_id(pid);controller=app.life.controllers.get(pid)
    if controller is None or controller.process.poll() is not None:raise ValueError('Сначала запустите выбранный профиль с настроенным отпечатком.')
    chosen=[item for item in CHECKERS if item[0] in names]
    if not chosen:raise ValueError('Выберите хотя бы один сайт.')
    report={'format':1,'profile':pid,'time':time.time(),'config_digest':digest(json.loads(app.store.get(pid)['config'])),
            'status':'navigation_requested','checks':[],'note':'Opening a page does not establish a checker verdict.'}
    folder=app.store.root/'observations';path=folder/(pid+'-checkers.json')
    if folder.is_symlink() or folder.is_junction() or path.is_symlink() or path.is_junction():raise ValueError('Небезопасный путь отчёта.')
    folder.mkdir(exist_ok=True)
    for name,url in chosen:
        row={'name':name,'url':url,'verdict':'not_measured'}
        try:controller.open_url(url);row['navigation']='requested'
        except RuntimeError as error:row.update(navigation='error',error=str(error))
        report['checks'].append(row)
        atomic_write(path,json.dumps(report,ensure_ascii=False,indent=2).encode())
    return report


def open_checkers(app):
    ids=app.selected()
    if len(ids)!=1:raise ValueError('Выберите один запущенный профиль.')
    pid=ids[0];w=tk.Toplevel(app.root);w.title('Проверки на сайтах');w.geometry('620x720')
    body=ttk.Frame(w,padding=20);body.pack(fill='both',expand=True)
    ttk.Label(body,text='Проверки выбранного профиля',font=('Segoe UI',17,'bold')).pack(anchor='w')
    ttk.Label(body,text='Сайты получат IP и отпечаток этого профиля. Их оценки нужно прочитать на странице; открытие вкладки не означает успешное прохождение.',wraplength=560).pack(anchor='w',pady=12)
    footer=ttk.Frame(body);footer.pack(side='bottom',fill='x',pady=8)
    scroll_area=ttk.Frame(body);scroll_area.pack(fill='both',expand=True)
    canvas=tk.Canvas(scroll_area,highlightthickness=0);scroll=ttk.Scrollbar(scroll_area,command=canvas.yview)
    scroll.pack(side='right',fill='y');canvas.pack(fill='both',expand=True);canvas.configure(yscrollcommand=scroll.set)
    items=ttk.Frame(canvas);window=canvas.create_window((0,0),window=items,anchor='nw')
    items.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
    def wheel(event):canvas.yview_scroll(-1 if event.delta>0 else 1,'units');return 'break'
    canvas.bind('<MouseWheel>',wheel)
    choices={}
    for name,url in CHECKERS:
        choices[name]=tk.BooleanVar(w,value=name in ('Pixelscan','BrowserLeaks · WebRTC','CreepJS'))
        check=ttk.Checkbutton(items,text=name,variable=choices[name]);check.pack(anchor='w',pady=3);check.bind('<MouseWheel>',wheel)
    status=tk.StringVar(w,value='Проверки ещё не запускались.')
    ttk.Label(footer,textvariable=status,wraplength=560).pack(anchor='w',pady=12)
    def run():
        report=request_checks(app,pid,[name for name,value in choices.items() if value.get()])
        failures=sum(row['navigation']=='error' for row in report['checks'])
        status.set(f"Отправлено запросов: {len(report['checks'])}. Ошибок навигации: {failures}. Вердикты сайтов не измерены.")
    ttk.Button(footer,text='Открыть выбранные в профиле',style='Accent.TButton',command=lambda:app.guard(run)).pack(side='left')
    ttk.Button(footer,text='Закрыть',command=w.destroy).pack(side='right')
    return w

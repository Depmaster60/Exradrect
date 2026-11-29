import json
import queue
import threading
import tkinter as tk
from tkinter import ttk, simpledialog
from .ui import App as Base
from .workspace_ui import WorkspaceShell
from .ui_components import center_dialog, dialog_heading


class App(WorkspaceShell, Base):
    def launch_profile(self,pid,*,extensions=False,open_url=None,browser_page=None):
        options = {'extensions':True} if extensions else {}
        if open_url is not None:options['open_url']=open_url
        if browser_page is not None:options['browser_page']=browser_page
        from .proxy_geo import needs_timezone_lookup,profile_proxy,resolve_connection_geo
        cfg_text=self.store.get(pid)['config'];cfg=json.loads(cfg_text)
        if not self.manager.before_launch(pid,cfg):return
        if not needs_timezone_lookup(cfg):return self.life.start(pid,**options)
        self.life.idle(pid)
        pending=getattr(self,'_geo_launches',None)
        if pending is None:self._geo_launches={};pending=self._geo_launches
        if pid in pending:raise ValueError('Часовой пояс этого профиля уже определяется.')
        proxy=profile_proxy(self.store,pid,cfg['proxy']);token=object();pending[pid]=token;results=queue.Queue()
        self.message.set('Определяем параметры выходного IP '+('назначенного прокси' if cfg['proxy'] else 'подключения/VPN')+' перед запуском…')
        def work():
            try:results.put((resolve_connection_geo(proxy),None))
            except Exception as error:results.put((None,ValueError(str(error))))
        threading.Thread(target=work,daemon=True,name='profile-timezone').start()
        def finish(result,error):
            if error:raise error
            self.life.start(pid,geo_result=result,expected_config=cfg_text,**options)
            values=[]
            if cfg['environment'].get('timezone_mode')=='proxy':values.append('пояс: '+result['environment']['timezone'])
            if cfg['environment'].get('languages_mode')=='proxy':values.append('языки: '+', '.join(result['environment'].get('languages',[])))
            self.message.set('Профиль запущен. IP: '+str(result.get('external_ip','не определён'))+'. '+('; '.join(values) if values else 'Параметры IP получены.'))
        def poll():
            if pending.get(pid) is not token:return
            try:result,error=results.get_nowait()
            except queue.Empty:self.root.after(75,poll);return
            pending.pop(pid,None);self.guard(lambda:finish(result,error))
        self.root.after(75,poll)

    def launch(self):
        ids=self.selected()
        if len(ids)==1:return self.launch_profile(ids[0])
        self.manager.enqueue(ids)

    def stop(self):
        pending=getattr(self,'_geo_launches',{})
        for pid in self.selected():
            if self.manager.cancel(pid):continue
            if pid in pending:pending.pop(pid,None)
            else:self.life.stop(pid)
        self.message.set('Ожидания запуска отменены; работающим профилям отправлено закрытие.')

    def checker_window(self):
        from .checker_ui import open_checkers
        return open_checkers(self)

    def fingerprint_window(self):
        from .fingerprint_ui import open_fingerprint
        return open_fingerprint(self)

    def check_fingerprint(self,pid=None):
        if pid is None:
            ids=self.selected()
            if len(ids)!=1: raise ValueError('Выберите один запущенный профиль.')
            pid=ids[0]
        from .observations import collect_observation,save_observation
        controller=self.life.controllers.get(pid)
        if controller is None or controller.process.poll() is not None:raise ValueError('Запустите профиль с настроенным отпечатком.')
        pending=getattr(self,'_environment_checks',None)
        if pending is None:self._environment_checks=set();pending=self._environment_checks
        if pid in pending:raise ValueError('Проверка этого профиля уже выполняется.')
        cfg=json.loads(self.store.get(pid)['config']);pending.add(pid);results=queue.Queue()
        self.message.set('Проверяем отпечаток в отдельной диагностической вкладке…')
        def work():
            try:results.put((collect_observation(controller),None))
            except Exception as error:results.put((None,RuntimeError(str(error))))
        def finish(observed,error):
            if error:raise error
            if controller.error:raise RuntimeError(controller.error)
            if self.life.controllers.get(pid) is not controller or controller.process.poll() is not None:
                raise ValueError('Профиль завершился или перезапустился во время проверки. Результат не сохранён.')
            effective=getattr(controller,'environment',None)
            report=save_observation(self.store,pid,cfg,observed,effective if isinstance(effective,dict) else None)
            differences=[item['field'] for item in report['checks'] if not item['matches']]
            self.message.set(('Отличаются: '+', '.join(differences)+'. ' if differences else 'Проверенные настройки вкладки совпадают. ' if report['checks'] else 'Наблюдения вкладки получены. ')+
                             'Отчёт сохранён. Workers и сетевые утечки этой проверкой не подтверждены.')
        def poll():
            try:observed,error=results.get_nowait()
            except queue.Empty:self.root.after(75,poll);return
            def complete():
                try:finish(observed,error)
                except Exception:
                    self.message.set('Проверка не завершена. Новые данные не сохранены.');raise
            pending.discard(pid);self.guard(complete)
        threading.Thread(target=work,daemon=True,name='fingerprint-observation').start()
        self.root.after(75,poll)

    def save_template(self):
        pid=self.selected()[0]
        name=simpledialog.askstring('Новый шаблон','Название шаблона:',parent=self.root)
        if name:
            self.templates.save(name,json.loads(self.store.get(pid)['config']))
            self.message.set('Шаблон сохранён. Cookies и данные сайтов не включены.')

    def organize_window(self):
        ids = self.selected()
        if self.trash_mode:
            raise ValueError('Сначала восстановите профили из корзины.')
        w = tk.Toplevel(self.root); w.title(self.tr('Массовое редактирование')); w.geometry('660x590'); w.configure(bg=self.colors.surface)
        w.transient(self.root)
        center_dialog(w,self.root)
        frame = ttk.Frame(w, padding=22); frame.pack(fill='both', expand=True)
        names = [json.loads(self.store.get(pid)['config'])['name'] for pid in ids]
        dialog_heading(frame,self.tr('Выбрано профилей: {count}').format(count=len(ids)),'tag',
                       ', '.join(names[:4])+(' …' if len(names)>4 else ''))
        modes = {'Добавить теги':'add', 'Удалить указанные теги':'remove', 'Заменить все теги':'replace'}
        modes={self.tr(label):value for label,value in modes.items()}
        mode = tk.StringVar(value=self.tr('Добавить теги')); tags = tk.StringVar()
        ttk.Combobox(frame, textvariable=mode, values=list(modes), state='readonly').pack(fill='x')
        ttk.Label(frame, text=self.tr('Теги через запятую')).pack(anchor='w', pady=(12,4))
        ttk.Entry(frame, textvariable=tags).pack(fill='x')
        ttk.Label(frame, text=self.tr('«Заменить все теги» с пустым полем удалит все теги.'), foreground=self.colors.muted).pack(anchor='w', pady=6)
        set_folder = tk.BooleanVar(); folder = tk.StringVar()
        set_label = tk.BooleanVar(); label = tk.StringVar()
        for title, enabled, value in [('Изменить папку',set_folder,folder), ('Изменить пользовательский статус',set_label,label)]:
            entry = ttk.Entry(frame, textvariable=value, state='disabled')
            ttk.Checkbutton(frame, text=self.tr(title), variable=enabled,
                            command=lambda e=entry,v=enabled:e.configure(state='normal' if v.get() else 'disabled')).pack(anchor='w', pady=(12,4))
            entry.pack(fill='x')
        ttk.Label(frame, text=self.tr('Отмеченное пустое поле очистит папку или статус.\nВсе выбранные профили должны быть остановлены.\nИзменения сохраняются вместе; прежние настройки остаются в истории.'),
                  foreground=self.colors.muted, wraplength=600).pack(anchor='w', pady=18)
        def apply():
            changed = self.service.organize(ids, tag_mode=modes[mode.get()],
                tags=tags.get().split(','), folder=folder.get() if set_folder.get() else None,
                label=label.get() if set_label.get() else None)
            self.message.set(f'Изменено профилей: {changed} из {len(ids)}.'); w.destroy()
        buttons = ttk.Frame(frame); buttons.pack(fill='x', side='bottom')
        ttk.Button(buttons, text=self.tr('Отмена'), command=w.destroy).pack(side='left')
        ttk.Button(buttons, text=self.tr('Применить к {count} профилям').format(count=len(ids)), style='Accent.TButton',
                   command=lambda:self.guard(apply)).pack(side='right')
        return w

    def template_window(self):
        w=tk.Toplevel(self.root);w.title(self.tr('Шаблоны • Extrad'));w.geometry('620x440');w.configure(bg=self.colors.surface)
        w.transient(self.root)
        center_dialog(w,self.root)
        frame=ttk.Frame(w,padding=22);frame.pack(fill='both',expand=True)
        dialog_heading(frame,self.tr('Создание из шаблона'),'layers',
                       self.tr('Сохраните настройки через меню профиля → «Сохранить шаблон».'))
        rows=self.templates.list();names=[r['name']+' · '+r['id'][:8] for r in rows]
        combo=ttk.Combobox(frame,values=names,state='readonly');combo.pack(fill='x')
        if rows:combo.current(0)
        prefix=tk.StringVar(value='Профиль');count=tk.StringVar(value='1')
        ttk.Label(frame,text=self.tr('Префикс названия')).pack(anchor='w',pady=(14,4));ttk.Entry(frame,textvariable=prefix).pack(fill='x')
        ttk.Label(frame,text=self.tr('Количество (1–500)')).pack(anchor='w',pady=(14,4));ttk.Entry(frame,textvariable=count).pack(fill='x')
        def create():
            if combo.current()<0:raise ValueError('Сначала сохраните шаблон.')
            ids=self.templates.create(rows[combo.current()]['id'],prefix.get(),int(count.get()))
            self.message.set(f'Создано профилей: {len(ids)}. Данные сайтов не копировались.');w.destroy()
        ttk.Button(frame,text=self.tr('Создать профили'),style='Accent.TButton',
                   state='normal' if rows else 'disabled',command=lambda:self.guard(create)).pack(anchor='e',pady=20)
        w.bind('<Escape>',lambda _:w.destroy())
        return w

    def backup_window(self):
        files=sorted((self.store.root/'backups').glob('*.exradrect'))
        self.preview('Резервные копии','Копии в стандартной папке:\n'+('\n'.join(p.name for p in files) or 'Пока нет копий.')+'\n\nСоздание: выберите остановленный профиль и нажмите «Резервная копия».\nКопии защищены DPAPI и привязаны к учётной записи Windows.\nКопии, сохранённые в другой папке, выбираются вручную.',self.restore_backup,'Восстановить из файла')

    def team_window(self):
        from .team_ui import TeamWindow
        return TeamWindow(self)

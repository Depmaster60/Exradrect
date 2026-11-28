"""Configuration-only team preview with explicit transfers and no fake cloud status."""
from .appearance import palette
import json
import queue
import threading
import uuid
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from .team_client import TeamClient
from .team_store import TeamError
from .ui_components import center_dialog, dialog_heading


class TeamWindow:
    def __init__(self, app):
        self.app, self.client, self.busy = app, None, False
        self.window = tk.Toplevel(app.root)
        self.window.title('Extrad — командные конфигурации (предварительная версия)')
        self.window.geometry('900x680')
        self.window.transient(app.root)
        center_dialog(self.window,app.root)
        self.window.configure(bg=palette(self.window).surface)
        form = ttk.Frame(self.window, padding=20)
        form.pack(fill='both', expand=True)
        tr=getattr(app,'tr',str)
        dialog_heading(form,tr('Командные конфигурации'),'users-round',
                       tr('Локальный тестовый сервер. Передаются только настройки, без cookies и сессий.'))
        self.endpoint = tk.StringVar(value='http://127.0.0.1:18744')
        ttk.Entry(form, textvariable=self.endpoint).pack(fill='x')
        ttk.Button(form, text='Подключить файл доступа…', command=self.connect).pack(anchor='w', pady=10)
        self.status = tk.StringVar(value='Не подключено. Для запуска сервера см. docs/TEAM.md.')
        ttk.Label(form, textvariable=self.status, wraplength=820).pack(anchor='w', pady=(0,12))
        self.table = ttk.Treeview(form, columns=('id','version'), show='headings', selectmode='browse')
        self.table.heading('id', text='UUID конфигурации на сервере')
        self.table.heading('version', text='Версия')
        self.table.column('id', width=590)
        self.table.column('version', width=90)
        self.table.pack(fill='both', expand=True)
        actions = ttk.Frame(form)
        actions.pack(fill='x', pady=12)
        for n,(label, fn) in enumerate([
                ('Обновить список', self.refresh), ('Отправить выбранный локальный профиль', self.upload),
                ('Скачать как новый профиль', self.download), ('Изменить название на сервере', self.rename),
                ('Участники / отзыв доступа', self.members), ('Создать файл доступа', self.invite),
                ('История и восстановление', lambda:self.versions(False)),
                ('Конфликты и восстановление', lambda:self.versions(True))]):
            ttk.Button(actions, text=label, command=lambda f=fn:self.guard(f)).grid(
                row=n//2, column=n%2, sticky='ew', padx=4, pady=4)
        actions.columnconfigure(0, weight=1)
        actions.columnconfigure(1, weight=1)

    def guard(self, fn):
        if self.busy:
            return
        try:
            if not self.client:
                raise ValueError('Сначала подключите файл доступа.')
            fn()
        except Exception as exc:
            messagebox.showerror('Командные конфигурации', str(exc), parent=self.window)

    def run(self, operation, completed):
        if self.busy:
            return
        self.busy = True
        self.status.set('Выполняется запрос…')
        results = queue.Queue()
        def worker():
            try: results.put((True, operation()))
            except Exception as exc: results.put((False, exc))
        threading.Thread(target=worker, daemon=True).start()
        def poll():
            if not self.window.winfo_exists():
                return
            try: ok, result = results.get_nowait()
            except queue.Empty:
                self.window.after(100, poll)
                return
            self.busy = False
            if not ok:
                code = (result.code if isinstance(result, TeamError) else str(result)
                        if isinstance(result, RuntimeError) else 'Соединение или обработка запроса не удались.')
                self.status.set('Ошибка: '+code)
                messagebox.showerror('Операция не выполнена', code, parent=self.window)
                return
            try:
                completed(result)
            except Exception as exc:
                self.status.set('Локальная обработка не завершена.')
                messagebox.showerror('Операция не выполнена', str(exc), parent=self.window)
        self.window.after(100, poll)

    def connect(self):
        if self.busy:
            return
        file = filedialog.askopenfilename(parent=self.window, title='Файл доступа DPAPI')
        if not file:
            return
        try:
            self.client = TeamClient.from_file(self.endpoint.get(), file)
            self.refresh()
        except Exception:
            self.client = None
            self.status.set('Не удалось прочитать файл доступа для текущего пользователя Windows.')

    def refresh(self):
        def done(rows):
            self.table.delete(*self.table.get_children())
            for row in rows:
                self.table.insert('', 'end', iid=row['id'], values=(row['id'], row['version']))
            self.status.set(f'Подключено. Конфигураций на сервере: {len(rows)}. Автосинхронизация выключена.')
        self.run(lambda:self.client.call('list'), done)

    def selected(self):
        items = self.table.selection()
        if not items:
            raise ValueError('Выберите конфигурацию на сервере.')
        return items[0]

    def upload(self):
        client = self.client
        local_id = self.app.selected()[0]
        config = json.loads(self.app.store.get(local_id)['config'])
        preview = json.dumps(config, ensure_ascii=False, indent=2)
        window = tk.Toplevel(self.window)
        window.title('Предпросмотр отправки настроек')
        window.geometry('650x520')
        text = tk.Text(window, wrap='word')
        text.pack(fill='both', expand=True)
        text.insert('1.0', preview)
        text.configure(state='disabled')
        def send():
            if self.busy:
                return
            if self.client is not client:
                messagebox.showerror('Подключение изменилось', 'Откройте предпросмотр заново для текущего подключения.', parent=window)
                return
            window.destroy()
            self.run(lambda:client.call('create', id=str(uuid.uuid4()), config=config),
                     lambda result:self.status.set('Создана серверная конфигурация '+result['id']+'. Обновите список.'))
        ttk.Button(window, text='Отправить настройки на сервер', command=send).pack(pady=8)

    def download(self):
        pid = self.selected()
        def done(result):
            import hashlib
            body = json.dumps(result['config'], ensure_ascii=False, sort_keys=True, separators=(',', ':'))
            if hashlib.sha256(body.encode()).hexdigest() != result['checksum']:
                raise ValueError('Контрольная сумма не совпадает.')
            local_id = self.app.store.create_many([result['config']])[0]
            self.app.refresh()
            self.status.set('Сохранено локально как новый профиль '+local_id+'. Сессия пуста.')
        self.run(lambda:self.client.call('get', id=pid), done)

    def rename(self):
        pid = self.selected()
        def loaded(snapshot):
            name = simpledialog.askstring('Название', 'Новое название конфигурации:',
                                          initialvalue=snapshot['config']['name'], parent=self.window)
            if not name:
                self.status.set('Изменение отменено.')
                return
            snapshot['config']['name'] = name
            def publish():
                lease = self.client.call('acquire', id=pid)
                try:
                    return self.client.call('publish', id=pid, fence=lease['fence'],
                                            base_version=snapshot['version'], config=snapshot['config'])
                finally:
                    try: self.client.call('release', id=pid, fence=lease['fence'])
                    except Exception: pass  # Lease expires after 60 s; publish result is authoritative.
            self.run(publish, lambda result:self.status.set('Сохранено на сервере. Версия '+str(result['version'])))
        self.run(lambda:self.client.call('get', id=pid), loaded)

    def members(self):
        client = self.client
        def loaded(rows):
            window = tk.Toplevel(self.window)
            window.title('Участники команды')
            table = ttk.Treeview(window, columns=('name','role','active'), show='headings', selectmode='browse')
            for key,title in [('name','Имя'),('role','Роль'),('active','Доступ')]: table.heading(key,text=title)
            for row in rows:
                table.insert('', 'end', iid=row['id'], values=(row['name'],row['role'],'Активен' if row['active'] else 'Отозван'))
            table.pack(fill='both', expand=True)
            def revoke():
                if self.busy: return
                if self.client is not client:
                    messagebox.showerror('Подключение изменилось', 'Откройте список участников заново.', parent=window)
                    return
                selection = table.selection()
                if not selection: return
                if not messagebox.askyesno('Отзыв доступа', 'Отозвать доступ? Уже скачанные копии останутся у участника.', parent=window): return
                window.destroy()
                self.run(lambda:client.call('revoke', member_id=selection[0]),
                         lambda _:self.status.set('Доступ участника отозван на сервере.'))
            ttk.Button(window, text='Отозвать доступ', command=revoke).pack(pady=10)
            def change_role():
                selection = table.selection()
                if not selection or self.busy: return
                if self.client is not client:
                    messagebox.showerror('Подключение изменилось', 'Откройте список заново.', parent=window)
                    return
                role = simpledialog.askstring('Роль', 'editor или viewer:', parent=window)
                if role not in ('editor', 'viewer'): return
                window.destroy()
                self.run(lambda:client.call('set_role', member_id=selection[0], role=role),
                         lambda _:self.status.set('Роль изменена на сервере.'))
            ttk.Button(window, text='Изменить роль', command=change_role).pack(pady=4)
            self.status.set('Список участников получен.')
        self.run(lambda:self.client.call('members'), loaded)

    def invite(self):
        from pathlib import Path
        from .credentials import invite_to_file
        name = simpledialog.askstring('Участник', 'Имя нового участника:', parent=self.window)
        if not name: return
        role = simpledialog.askstring('Роль', 'editor — редактирование; viewer — просмотр:',
                                      initialvalue='viewer', parent=self.window)
        if role not in ('editor', 'viewer'): return
        file = filedialog.asksaveasfilename(parent=self.window, title='Новый файл доступа', defaultextension='.key')
        if not file: return
        if Path(file).exists(): raise ValueError('Выберите новое имя файла доступа.')
        def done(result):
            self.status.set('Файл доступа создан на 24 часа. Доступен только текущему пользователю Windows.')
        client = self.client
        self.run(lambda:invite_to_file(client, file, name, role), done)

    def versions(self, conflicts=False):
        client, pid = self.client, self.selected()
        def fetch():
            return client.call('get', id=pid), client.call('conflicts' if conflicts else 'history', id=pid)
        def loaded(result):
            snapshot, rows = result
            window = tk.Toplevel(self.window)
            window.title('Конфликты' if conflicts else 'История настроек')
            window.geometry('850x620')
            ttk.Label(window, text=f'Текущая версия: {snapshot["version"]}. Восстановление создаёт новую версию.').pack(pady=8)
            table = ttk.Treeview(window, columns=('source','checksum'), show='headings', height=6)
            table.heading('source', text='Конфликт / версия')
            table.heading('checksum', text='SHA-256')
            table.pack(fill='x', padx=12)
            for i,row in enumerate(rows):
                table.insert('', 'end', iid=str(i), values=(row['id'] if conflicts else row['version'], row['checksum']))
            preview = tk.Text(window, wrap='none', height=15)
            preview.pack(fill='both', expand=True, padx=12, pady=8)
            preview.configure(state='disabled')
            state = {}
            def display(data, row):
                if not window.winfo_exists(): return
                import difflib, hashlib
                body = json.dumps(data['config'], ensure_ascii=False, sort_keys=True, separators=(',', ':'))
                if hashlib.sha256(body.encode()).hexdigest() != data['checksum']:
                    raise ValueError('Контрольная сумма версии не совпадает.')
                text = '\n'.join(difflib.unified_diff(
                    json.dumps(snapshot['config'],ensure_ascii=False,indent=2,sort_keys=True).splitlines(),
                    json.dumps(data['config'],ensure_ascii=False,indent=2,sort_keys=True).splitlines(),
                    fromfile='Текущая версия',tofile='Выбранная версия',lineterm=''))
                preview.configure(state='normal');preview.delete('1.0','end')
                preview.insert('1.0',text or 'Настройки совпадают.');preview.configure(state='disabled')
                state['row'] = row
                self.status.set('Версия загружена для просмотра.')
            def inspect():
                selected = table.selection()
                if not selected or self.busy: return
                if client is not self.client: return
                row = rows[int(selected[0])]
                state.clear()
                if conflicts:
                    display({'config':json.loads(row['config']), 'checksum':row['checksum']},row)
                else:
                    self.run(lambda:client.call('revision',id=pid,version=row['version']),lambda data:display(data,row))
            def restore():
                if self.busy or client is not self.client: return
                row = state.get('row')
                if row is None:
                    messagebox.showinfo('Предпросмотр', 'Сначала нажмите «Посмотреть изменения».',parent=window)
                    return
                if not messagebox.askyesno('Восстановление', 'Сохранить показанную конфигурацию новой версией? Предыдущие версии останутся в истории.',parent=window): return
                def operation():
                    lease = client.call('acquire',id=pid)
                    try:
                        return client.call('restore',id=pid,fence=lease['fence'],base_version=snapshot['version'],
                                           source='conflict' if conflicts else 'revision',
                                           source_id=row['id'] if conflicts else row['version'])
                    finally:
                        try: client.call('release',id=pid,fence=lease['fence'])
                        except Exception: pass
                window.destroy()
                self.run(operation,lambda data:self.status.set('Восстановлено на сервере. Новая версия '+str(data['version'])))
            ttk.Button(window,text='Посмотреть изменения',command=lambda:self.guard(inspect)).pack(side='left',padx=12,pady=8)
            ttk.Button(window,text='Восстановить показанную версию',command=lambda:self.guard(restore)).pack(side='right',padx=12,pady=8)
            self.status.set('Список конфликтов получен.' if conflicts else 'История получена.')
        self.run(fetch,loaded)

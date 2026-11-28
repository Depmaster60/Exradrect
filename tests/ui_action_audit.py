"""Real Tk callback audit with temporary files; external boundaries are marked."""
import json
from pathlib import Path
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
from exradrect.store import Store
from exradrect.lifecycle import Lifecycle
from exradrect.platform_win import discover_browser
from exradrect.dashboard import App


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def button(parent,text):
    return next(w for w in descendants(parent) if w.winfo_class()=='TButton' and w.cget('text')==text)


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    folder=Path(temp); store=Store(folder); root=tk.Tk(); errors=[]; audited=[]
    root.report_callback_exception=lambda *args:errors.append('Tk callback failed')
    life=Lifecycle(store,discover_browser(),scanner=lambda:[])
    app=App(root,store,life,'http://127.0.0.1:18743/')
    def dialogs(): return [w for w in root.winfo_children() if isinstance(w,tk.Toplevel)]
    def close_dialogs():
        for w in dialogs(): w.destroy()
        root.update()
    def selected(pid):
        app.mode(False); app.reset_filters(); app.table.selection_set(pid); root.update()
    def menu(label):
        for index in range(app.more.index('end')+1):
            if app.more.type(index)=='command' and app.more.entrycget(index,'label')==label:
                app.more.invoke(index); root.update(); return
        raise AssertionError(label)
    def error(*args,**kwargs): errors.append(str(args[0]) if args else 'dialog error')
    with patch('tkinter.messagebox.showerror',side_effect=error), patch('tkinter.messagebox.askyesno',return_value=True):
        try:
            # Create through the actual editor and Save button.
            app.create_button.invoke(); root.update()
            editor=dialogs()[-1]
            entries=[w for w in descendants(editor) if w.winfo_class()=='TEntry']
            entries[0].delete(0,'end'); entries[0].insert(0,'Аудит кнопок')
            button(editor,'Сохранить').invoke(); root.update()
            pid=store.list()[0]['id']; selected(pid); audited.append('create/editor/save')
            button(app.actions,'Изменить').invoke(); root.update()
            editor=dialogs()[-1]; entries=[w for w in descendants(editor) if w.winfo_class()=='TEntry']
            entries[1].insert(0,'Заметка аудита')
            button(editor,'Сохранить').invoke(); root.update()
            assert json.loads(store.get(pid)['config'])['description']=='Заметка аудита'
            audited.append('edit/notes/save')
            menu('История'); history=dialogs()[-1]
            controls=list(descendants(history))
            period=next(w for w in controls if w.winfo_class()=='TCombobox' and 'Свой период' in w['values'])
            period.set('Свой период'); period.event_generate('<<ComboboxSelected>>');root.update()
            dates=[w for w in controls if w.winfo_class()=='TEntry']
            for entry in dates:
                entry.delete(0,'end');entry.insert(0,'01.01.2020')
            table=next(w for w in controls if w.winfo_class()=='Treeview')
            button(history,'Применить период').invoke()
            assert not table.get_children()
            period.set('Весь журнал');period.event_generate('<<ComboboxSelected>>');root.update()
            assert table.get_children()
            button(history,'Восстановить предыдущую конфигурацию').invoke(); root.update()
            assert json.loads(store.get(pid)['config'])['description']==''
            audited.append('history/restore revision')
            selected(pid); menu('Дублировать')
            assert len(store.list())==2; audited.append('duplicate settings')
            selected(pid)
            with patch('exradrect.dashboard.simpledialog.askstring',return_value='Аудит'):
                menu('Сохранить шаблон')
            app.nav['templates'].invoke(); root.update()
            template=dialogs()[-1]
            button(template,'Создать профили').invoke(); root.update()
            assert len(store.list())==3; audited.append('templates/save/create')
            selected(pid); export=folder/'export.json'
            with patch('tkinter.filedialog.asksaveasfilename',return_value=str(export)):
                menu('Экспорт настроек')
            assert len(json.loads(export.read_text(encoding='utf-8'))['profiles'])==1
            with patch('tkinter.filedialog.askopenfilename',return_value=str(export)):
                app.import_button.invoke(); root.update()
            button(dialogs()[-1],'Создать все профили').invoke(); root.update()
            assert len(store.list())==4; audited.append('export/import/preview/apply')
            selected(pid); store.path(pid).mkdir(); (store.path(pid)/'fixture').write_bytes(b'audit')
            backup=folder/'copy.exradrect'
            with patch('tkinter.filedialog.asksaveasfilename',return_value=str(backup)):
                menu('Резервная копия')
            assert backup.exists()
            app.nav['backup'].invoke(); root.update()
            with patch('tkinter.filedialog.askopenfilename',return_value=str(backup)):
                button(dialogs()[-1],'Восстановить из файла').invoke(); root.update()
            restored=next(p for p in store.list() if p['state']=='recovery')
            assert (store.path(restored['id'])/'fixture').read_bytes()==b'audit'
            selected(restored['id']); menu('Восстановление')
            assert store.get(restored['id'])['state']=='stopped'
            close_dialogs(); audited.append('DPAPI backup/restore/recovery')
            # Browser buttons: dispatch only, no real browser process here.
            selected(pid)
            geo = {'external_ip': '192.0.2.12', 'environment': {
                'timezone': 'Europe/Tallinn', 'languages': ['et-EE', 'et'],
            }}
            with patch('exradrect.proxy_geo.resolve_connection_geo', return_value=geo), \
                    patch.object(life,'start') as start, patch.object(life,'stop') as stop:
                app.launch_button.invoke()
                deadline = time.monotonic() + 2
                while not start.called and time.monotonic() < deadline:
                    root.update(); time.sleep(.02)
                start.assert_called_once_with(pid, geo_result=geo, expected_config=store.get(pid)['config'])
                assert button(app.actions,'Закрыть').instate(['disabled'])
                store.state(pid,'running'); app.refresh()
                assert app.launch_button.instate(['disabled'])
                button(app.actions,'Закрыть').invoke(); root.update()
                stop.assert_called_once_with(pid)
                store.state(pid,'stopped'); app.refresh()
            audited.append('launch/close dispatch only; browser NOT verified')
            core=folder/'chrome.exe'; core.write_bytes(b'audit-placeholder-not-executable')
            with patch('tkinter.filedialog.askopenfilename',return_value=str(core)):
                app.settings()
            assert life.browser==str(core)
            assert json.loads((folder/'settings.json').read_text())['browser']==str(core)
            menu('Диагностика'); close_dialogs()
            life.browser=''; menu('Диагностика'); close_dialogs()
            audited.append('core selection/diagnostics including missing core')
            app.help(); close_dialogs(); audited.append('help')
            app.nav['team'].invoke(); root.update()
            assert dialogs(); close_dialogs(); audited.append('team window; external server NOT verified')
            # New diagnostic UI: worker boundary mocked, real widgets and callback queue.
            app.show_proxies(); root.update()
            diagnostic=button(app.proxy_library_view,'Диагностика')
            assert diagnostic.winfo_ismapped()
            diagnostic.invoke(); root.update()
            check=dialogs()[-1]; entries=[w for w in descendants(check) if w.winfo_class()=='TEntry']
            entries[0].insert(0,'example.test:1081:account:AUDIT-SECRET')
            with patch('exradrect.proxy_ui.diagnose_proxy',return_value={'ok':False,'error_code':'dns_failed'}) as worker:
                button(check,'Проверить подключение').invoke()
                limit=time.monotonic()+2
                while str(button(check,'Проверить подключение').cget('state'))=='disabled' and time.monotonic()<limit:
                    root.update(); time.sleep(.02)
                assert worker.call_count==1
                text=next(w for w in descendants(check) if isinstance(w,tk.Text)).get('1.0','end')
                assert 'dns_failed' in text and 'AUDIT-SECRET' not in text
            button(check,'Закрыть').invoke(); root.update()
            assert 'AUDIT-SECRET' not in (folder/'events.jsonl').read_text(encoding='utf-8')
            audited.append('authenticated diagnostic window/background/result redaction; network mocked')
            app.mode(False); selected(pid)
            app.delete_button.invoke(); root.update(); app.undo_button.invoke(); root.update()
            assert store.get(pid)['trashed'] is None
            audited.append('delete/undo; remaining bulk/filters/proxy assignment covered by ui_workspace_smoke')
            assert not errors, errors
            print(json.dumps({'status':'PASS','checks':audited},ensure_ascii=True,indent=2))
        finally:
            root.destroy(); store.close()

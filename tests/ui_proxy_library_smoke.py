"""Owned disposable UI fixture; never contacts an external proxy."""
import json
import sys
import time
import tempfile
import tkinter as tk
from pathlib import Path
from unittest.mock import patch
from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.store import Store
from exradrect.proxy_library import parse_import


def descendants(widget):
    for child in widget.winfo_children():yield child;yield from descendants(child)


with tempfile.TemporaryDirectory() as temp:
    store=Store(temp);pid=store.create_many([{'name':'Тестовый профиль'}])[0]
    root=tk.Tk()
    try:
        app=App(root,store,Lifecycle(store,'',scanner=lambda:[]),'')
        app.show_proxies();root.title('Exradrect — проверка нового раздела прокси');root.update()
        view=app.proxy_library_view
        dialog=view.open_import();root.update()
        raw=next(w for w in descendants(dialog) if isinstance(w,tk.Text))
        buttons={w.cget('text'):w for w in descendants(dialog) if w.winfo_class()=='TButton'}
        imported='socks5://user:TEST-PASSWORD@proxy.example:1080{Рабочий}\nhttps://proxy.example:443{Резервный}'
        # Exercise the actual import field, including a Russian-layout physical V.
        with patch('exradrect.clipboard_win.read_text',return_value=imported):
            raw.focus_force();root.update()
            for sequence in ('<<Paste>>','<Shift-Insert>','<Control-KeyPress>'):
                raw.delete('1.0','end')
                if sequence=='<Control-KeyPress>':raw.event_generate(sequence,keycode=86)
                else:raw.event_generate(sequence)
                root.update();assert raw.get('1.0','end-1c')==imported,sequence
            raw.tag_add('sel','1.0','end-1c');buttons['Вставить'].invoke();root.update()
            assert raw.get('1.0','end-1c')==imported
            raw.delete('1.0','end')
            next(w for w in raw.winfo_children() if isinstance(w,tk.Menu)).invoke(0)
            root.update();assert raw.get('1.0','end-1c')==imported
            assert raw.bind('<Button-3>')
        buttons['Распознать'].invoke();root.update();buttons['Добавить'].invoke();root.update()
        assert len(view.table.get_children())==2
        view.sort('id')
        view.sort('id')
        view.table.focus('2');view.table.selection_set('2');root.update()
        view.refresh();root.update()
        assert view.table.get_children()==('2','1') and view.table.focus()=='2'
        assert view.table.selection()==('2',) and view.table.set('2','check')=='☑'
        assert 'TEST-PASSWORD' not in str([view.table.item(i) for i in view.table.get_children()])
        view.table.selection_set('1');view.assign();root.update()
        assignment=next(w for w in descendants(root) if isinstance(w,tk.Toplevel))
        next(w for w in descendants(assignment) if w.winfo_class()=='TButton' and w.cget('text')=='Назначить').invoke();root.update()
        assert json.loads(store.get(pid)['config'])['proxy']['auth']=='managed'
        assigned=json.loads(store.get(pid)['config'])['environment']
        assert assigned['timezone_mode']==assigned['geolocation_mode']==assigned['languages_mode']=='proxy'
        assert 'webrtc' not in assigned
        with patch('exradrect.proxy_geo.resolve_proxy_geo',return_value={'external_ip':'203.0.113.42','country':'EE','city':'Tallinn'}), patch('exradrect.proxy_check.check_proxy',return_value={'ok':True,'external_ip':'203.0.113.42','elapsed_ms':25}):
            view.check()
            deadline=time.monotonic()+5
            while view.busy and time.monotonic()<deadline:root.update();time.sleep(.01)
        assert not view.busy;assert view.table.set('1','ip')=='203.0.113.42'
        assert view.table.set('1','place')=='EE, Tallinn' and view.table.set('1','checked')!='—'
        from exradrect.proxy_ui import report_text
        assert 'Внешний IP (IPv4): 203.0.113.42' in report_text(view.rows['1']['result'])
        filters = next(w for w in descendants(view) if w.winfo_class()=='TCombobox'
                       and 'Выходной IPv4' in w['values'])
        filters.set('Выходной IPv4')
        filters.event_generate('<<ComboboxSelected>>')
        root.update()
        assert view.table.get_children()==('1',)
        filters.current(0)
        filters.event_generate('<<ComboboxSelected>>')
        root.update()
        view.library.add(parse_import('socks5://other:OTHER@proxy.example:1080'))
        view.refresh()
        assert view.rows['1']['profiles']==[(pid,'Тестовый профиль')] and not view.rows['3']['profiles']
        profile_dialog=app.assign_proxy(pid)
        source=next(w for w in descendants(profile_dialog)
                    if w.winfo_class()=='TCombobox' and 'Ввести адрес вручную' in w['values'])
        source.current(3);source.event_generate('<<ComboboxSelected>>')
        next(w for w in descendants(profile_dialog) if w.winfo_class()=='TButton' and w.cget('text')=='Сохранить').invoke()
        root.update()
        assert view.rows['3']['profiles']==[(pid,'Тестовый профиль')] and not view.rows['1']['profiles']
        view.edit();root.update()
        edit=next(w for w in descendants(root) if isinstance(w,tk.Toplevel))
        edit.destroy()
        view.table.selection_set('2');view.remove();root.update();assert '2' not in view.table.get_children()
        view.restore();root.update();assert '2' in view.table.get_children()
        app.mode(False);root.update();assert app.table.winfo_ismapped()
        app.show_proxies();root.update();assert view.table.winfo_ismapped()
        root.geometry('1100x680');root.update()
        for w in descendants(view):
            if w.winfo_class()=='TButton' and w.winfo_ismapped():assert w.winfo_rootx()+w.winfo_width()<=root.winfo_rootx()+root.winfo_width()
        single = view.open_add()
        root.update()
        with patch('exradrect.clipboard_win.read_text', return_value='https://single:SECRET@single.example:443'):
            next(w for w in descendants(single) if w.winfo_class()=='TButton' and w.cget('text')=='Вставить').invoke()
        fields = [w for w in descendants(single) if w.winfo_class()=='TEntry']
        assert [w.get() for w in fields] == ['', 'single.example:443', 'single', 'SECRET']
        assert fields[-1].cget('show')=='•'
        next(w for w in descendants(single) if w.winfo_class()=='TButton' and w.cget('text')=='Добавить').invoke()
        assert view.library.credentials(4).scheme=='https'
        assert view.library.credentials(4).username=='single'
        for index, (raw_ip, normalized, version) in enumerate([
            ('192.0.2.4:3128', '192.0.2.4:3128', 4),
            ('2001:db8::1:1080', '[2001:db8::1]:1080', 6),
        ], start=5):
            single = view.open_add()
            root.update()
            buttons = {w.cget('text'):w for w in descendants(single) if w.winfo_class()=='TButton'}
            with patch('exradrect.clipboard_win.read_text', return_value=raw_ip+'\r\n'):
                buttons['Вставить'].invoke()
            fields = [w for w in descendants(single) if w.winfo_class()=='TEntry']
            assert [w.get() for w in fields] == ['', normalized, '', '']
            labels = [w for w in descendants(single) if w.winfo_class()=='TLabel' and w.cget('textvariable')]
            assert any(w.getvar(w.cget('textvariable')) == f'Адрес IPv{version} и порт' for w in labels)
            buttons['Добавить'].invoke()
            assert view.library.credentials(index).host == (normalized.split(']:')[0][1:] if version==6 else raw_ip.split(':')[0])
        view.library.checked(6, 1, {'ok':True,'external_ip':'2001:db8::42'})
        filters.set('Выходной IPv6')
        filters.event_generate('<<ComboboxSelected>>')
        root.update()
        assert view.table.get_children()==('6',)
        assert 'Внешний IP (IPv6): 2001:db8::42' in report_text(view.rows['6']['result'])
        path = Path(temp) / 'partial.csv'
        path.write_text('scheme;host;port;login;password\nhttp;192.0.2.44;8080;user;PRIVATE\n'
                        'http;192.0.2.45;wrong;user;PRIVATE\nsocks5;2001:db8::8;1081;;\n',encoding='utf-8')
        dialog = view.open_import()
        root.update()
        buttons = {w.cget('text'):w for w in descendants(dialog) if w.winfo_class()=='TButton'}
        with patch('exradrect.proxy_library_ui.filedialog.askopenfilename', return_value=str(path)), \
                patch('tkinter.messagebox.showerror', side_effect=AssertionError('Import should show a row error')):
            buttons['Из TXT / CSV'].invoke()
            root.update()
            preview = next(w for w in descendants(dialog) if w.winfo_class()=='Treeview')
            items = preview.get_children()
            assert [preview.set(item,'line') for item in items] == ['2','3','4']
            assert preview.tag_has('row_error',items[1])
            assert 'порт' in preview.set(items[1], 'detail')
            assert 'PRIVATE' not in str([preview.item(item,'values') for item in items])
            assert next(w for w in descendants(dialog) if isinstance(w,tk.Text)).get('1.0','end-1c') == ''
            buttons['Добавить'].invoke()
        root.update()
        assert view.library.credentials(7).password == 'PRIVATE'
        assert view.library.credentials(8).host == '2001:db8::8'
        assert 'Пропущено строк с ошибками — 1.' in app.message.get()
        print('PASS: paste and file import with row errors, credential privacy, profile assignment, background check, edit, delete/undo, navigation, minimum width',flush=True)
        if '--visual' in sys.argv:
            root.geometry('1480x850');root.after(180000,root.destroy);root.mainloop()
    finally:
        try:root.destroy()
        except tk.TclError:pass
        store.close()

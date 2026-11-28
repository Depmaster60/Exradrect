"""Actual light editor widgets, temporary profiles; no Chromium/network claim."""
import json
from pathlib import Path
import tempfile
import tkinter as tk
from unittest.mock import patch
from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.store import Store


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
    store=Store(temporary);root=tk.Tk();errors=[]
    try:
        pid=store.create_many([{'name':'Settings QA'}])[0]
        app=App(root,store,Lifecycle(store,'',scanner=lambda:[]),'')
        root.report_callback_exception=lambda *args:errors.append(args)
        root.update();app.table.selection_set(pid)
        with patch('exradrect.platform_win.file_version',return_value='159.0.8153.0'):
            dialog=app.fingerprint_window();root.update();controls=dialog.controls
            buttons=controls['webrtc_buttons']
            assert [button.cget('text') for button in buttons.values()]==['Переадресация','Подмена','Реальный','Отключить','Прокси UDP']
            for mode in ('spoof','disabled','socks5_udp'):
                assert str(buttons[mode].cget('state'))=='disabled'
                buttons[mode].invoke();assert controls['webrtc'].get()=='protected'
            for mode in ('protected','real'):
                buttons[mode].invoke();root.update();assert controls['webrtc'].get()==mode
                buttons[mode].event_generate('<Enter>');root.update()
                buttons[mode].event_generate('<Leave>');root.update()
            buttons['protected'].invoke();root.update()
            assert controls['webgl_image'].cget('state')=='disabled'
            assert controls['client_rects'].cget('state')=='disabled'
            controls['arguments'].insert('1.0','--mute-audio');root.update()
            assert controls['enabled'].get(),'Editing arguments must enable their configuration'
            for key,value in {'webgpu_mode':'disabled','acceleration':'off','ui_language_mode':'manual',
                              'ui_language':'en-US','geolocation_mode':'blocked','dnt':'on',
                              'cpu_mode':True,'cpu':'8','memory_mode':True,'memory':'4'}.items():
                controls[key].set(value)
            root.update();controls['save']();root.update()
            env=json.loads(store.get(pid)['config'])['environment']
            assert env['webgpu_mode']=='disabled' and env['hardware_acceleration'] is False
            assert env['ui_language']=='en-US' and env['geolocation_mode']=='blocked'
            assert env['cpu']==8 and env['device_memory']==4 and env['dnt'] is True
            assert env['extra_args']==['--mute-audio']
            dialog=app.fingerprint_window();root.update()
            assert dialog.controls['arguments'].get('1.0','end').strip()=='--mute-audio'
            dialog.controls['save']();root.update()
            assert json.loads(store.get(pid)['config'])['environment']==env
            dialog=app.fingerprint_window();root.update()
            dialog.controls['webrtc'].set('real')
            dialog.controls['bind_to_proxy']();root.update();dialog.controls['save']();root.update()
            linked=json.loads(store.get(pid)['config'])['environment']
            assert linked['timezone_mode']==linked['geolocation_mode']==linked['languages_mode']=='proxy'
            assert 'webrtc' not in linked and 'ui_language' not in linked
        assert not errors,errors
    finally:root.destroy();store.close()
print('PASS: light editor, disabled unsupported switches, argument edits, modes persistence and reopen; native/browser APIs NOT verified')

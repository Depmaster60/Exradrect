import argparse
import json
import os
from pathlib import Path
import sys
import tkinter as tk
from tkinter import messagebox
from .platform_win import InstanceLock, discover_browser
from .store import Store
from .lifecycle import Lifecycle
from .dashboard import App
from .diagnostic import serve
from .startup import browser_setting


def main():
    if sys.argv[1:2]==['--team-server']:
        from .team_server import main as team_main
        del sys.argv[1]
        return team_main()
    parser=argparse.ArgumentParser(description='Exradrect browser workspaces')
    parser.add_argument('--data',type=Path,default=Path(os.environ.get('LOCALAPPDATA','.'))/'Exradrect')
    parser.add_argument('--browser',default='')
    parser.add_argument('--fallback-browser',default='',help=argparse.SUPPRESS)
    parser.add_argument('--open-url',metavar='HTTP_URL')
    if '--open-url' in sys.argv and (sys.argv.count('--open-url')!=1 or sys.argv.index('--open-url')!=len(sys.argv)-2):
        parser.error('--open-url requires a single final URL')
    args=parser.parse_args()
    if sys.platform!='win32':raise SystemExit('Exradrect 0.1 поддерживает только Windows 10/11 x64.')
    args.data.mkdir(parents=True,exist_ok=True)
    if args.open_url is not None:
        from .link_requests import submit
        submit(args.data,args.open_url)
    try:lock=InstanceLock(args.data/'manager.lock')
    except RuntimeError:
        if args.open_url is not None:return
        raise
    store=None; server=None
    try:
        store=Store(args.data)
        settings=args.data/'settings.json'
        choice=args.browser or (args.fallback_browser if not settings.exists() else '')
        browser, warning=browser_setting(settings,choice)
        life=Lifecycle(store,browser)
        root=tk.Tk()
        try:server=serve(); url=f'http://127.0.0.1:{server.server_port}/'
        except OSError:url='Тестовый порт 18743 занят. Страница не запущена.'
        App(root,store,life,url)
        if warning:
            root.after_idle(lambda:messagebox.showwarning('Настройки браузера',warning,parent=root))
        root.mainloop()
    finally:
        if server:server.shutdown();server.server_close()
        if store:store.close()
        lock.close()


if __name__=='__main__':
    main()


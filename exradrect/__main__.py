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
    parser=argparse.ArgumentParser(description='Exradrect browser workspaces')
    parser.add_argument('--data',type=Path,default=Path(os.environ.get('LOCALAPPDATA','.'))/'Exradrect')
    parser.add_argument('--browser',default='')
    args=parser.parse_args()
    if sys.platform!='win32':raise SystemExit('Exradrect 0.1 поддерживает только Windows 10/11 x64.')
    args.data.mkdir(parents=True,exist_ok=True)
    lock=InstanceLock(args.data/'manager.lock')
    store=None; server=None
    try:
        store=Store(args.data)
        settings=args.data/'settings.json'
        browser, warning=browser_setting(settings,args.browser)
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


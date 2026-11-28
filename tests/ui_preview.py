"""Disposable visual fixture. Never opens a browser or user data store."""
import tempfile
from pathlib import Path
import tkinter as tk
from exradrect.store import Store
from exradrect.lifecycle import Lifecycle
from exradrect.dashboard import App


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    store=Store(temp)
    store.create_many([
        {'name':'Рабочий профиль', 'folder':'Работа', 'tags':['основной'], 'label':'Готов',
         'description':'Ежедневные задачи', 'proxy':{'scheme':'http','host':'192.0.2.10','port':8080,'auth':'none'}},
        {'name':'Тестирование сайта', 'folder':'Тестирование', 'tags':['QA','desktop'],
         'description':'Проверка отображения страниц'},
        {'name':'Личный профиль', 'folder':'Личное', 'tags':['личный']},
        {'name':'Новый проект', 'folder':'Работа', 'tags':['проект'],
         'proxy':{'scheme':'socks5','host':'198.51.100.20','port':1080,'auth':'none'}}])
    root=tk.Tk()
    app=App(root,store,Lifecycle(store,'',scanner=lambda:[]),'')
    root.title('Exradrect — проверка интерфейса · тестовые данные')
    root.mainloop()
    store.close()

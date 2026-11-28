"""Experimental environment editor; native parameters are labeled explicitly."""
import json
import tkinter as tk
from tkinter import ttk
from .entry_edit import install_entry_editing

PRESETS={
    'Английский · Лондон':{'languages':['en-GB','en'],'timezone':'Europe/London','cpu':8,'screen':{'width':1920,'height':1080,'scale':1}},
    'Русский · Новосибирск':{'languages':['ru-RU','ru','en-US','en'],'timezone':'Asia/Novosibirsk','cpu':8,'screen':{'width':1920,'height':1080,'scale':1}},
    'Английский · Нью-Йорк':{'languages':['en-US','en'],'timezone':'America/New_York','cpu':8,'screen':{'width':1920,'height':1080,'scale':1}},
}


def open_fingerprint(app):
    from .fingerprint_editor import open_editor
    return open_editor(app)

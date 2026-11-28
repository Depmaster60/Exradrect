"""Appearance preferences and the shared Tk/ttk palette for the manager."""
from dataclasses import asdict, dataclass, replace
import json
import math
import tkinter as tk
from tkinter import ttk

from .archives import atomic_write


@dataclass
class Palette:
    surface: str = '#ffffff'
    panel: str = '#f6f3fc'
    inset: str = '#eee9f8'
    ink: str = '#252035'
    muted: str = '#655e75'
    line: str = '#d8d2e4'
    accent: str = '#6641bd'
    hover: str = '#53339f'
    on_accent: str = '#fffaff'
    selected: str = '#e7defb'
    nav: str = '#28203c'
    nav_text: str = '#e2d9f5'
    nav_active: str = '#59447e'
    success: str = '#21694e'
    success_bg: str = '#e2f4ea'
    danger: str = '#a5394b'
    danger_bg: str = '#fce8ed'
    warning: str = '#905a12'


LIGHT = Palette()
DARK = Palette(surface='#15151c', panel='#202029', inset='#2c293a', ink='#f5efff',
               muted='#c3b9cf', line='#50495e', accent='#b696ff', hover='#caafff',
               on_accent='#211432', selected='#443557', nav='#191525', nav_text='#e5dcf5',
               nav_active='#493860', success='#84ddb1', success_bg='#233d32',
               danger='#ffadbe', danger_bg='#432c38', warning='#f4c178')


@dataclass(frozen=True)
class Appearance:
    theme: str = 'dark'
    compact: bool = False
    summary: bool = True
    accent: str = 'iris'
    language: str = 'ru'

    @classmethod
    def load(cls, path):
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(data, dict):
                return cls()
            accent = data.get('accent')
            return cls('dark' if data.get('theme') == 'dark' else 'light',
                       data.get('compact') is True, data.get('summary') is not False,
                       accent if accent in ('iris','ocean','berry') else 'iris',
                       'en' if data.get('language')=='en' else 'ru')
        except (ValueError, OSError):
            return cls()

    def save(self, path):
        atomic_write(path, json.dumps(asdict(self), indent=2).encode())


def palette(widget):
    return getattr(widget._root(), 'exradrect_palette', LIGHT)


def rounded_buttons(root, style, name, normal, hover, disabled):
    """Stretch the center of a small rounded tile while keeping its corners intact."""
    tiles = getattr(root, '_button_tiles', {})
    element = name + '.rounded'
    if element not in tiles:
        tiles[element] = [tk.PhotoImage(master=root,width=88,height=36) for _ in range(3)]
        base, active, off = tiles[element]
        style.element_create(element,'image',base,('disabled',off),('active',active),
                             border=8,padding=0,width=1,height=1,sticky='nsew')
        style.layout(name,[(element,{'sticky':'nsew','children':[
            ('Button.focus',{'sticky':'nsew','children':[
                ('Button.padding',{'sticky':'nsew','children':[('Button.label',{'sticky':'nsew'})]})
            ]})
        ]})])
        root._button_tiles = tiles
    for image, color in zip(tiles[element], (normal,hover,disabled)):
        for y in range(36):
            dy = max(0, 8-y, y-27)
            inset = 8-int(math.sqrt(64-dy*dy))
            image.put(color,to=(inset,y,88-inset,y+1))


def apply_theme(root, appearance):
    target = DARK if appearance.theme == 'dark' else LIGHT
    if appearance.accent != 'iris':
        pairs = {
            ('ocean','light'): ('#166879','#115566','#d9eff1'),
            ('ocean','dark'): ('#89dce9','#b5edf4','#24444c'),
            ('berry','light'): ('#994571','#7e325c','#f6e0ec'),
            ('berry','dark'): ('#f2a8cd','#fac4de','#4d3144'),
        }
        accent, hover, selection = pairs[appearance.accent,appearance.theme]
        target = replace(target, accent=accent, hover=hover, selected=selection)
    p = palette(root)
    previous = asdict(p)
    if p is LIGHT:
        p = root.exradrect_palette = replace(target)
    else:
        vars(p).update(asdict(target))
    style = ttk.Style(root)
    if style.theme_use() != 'clam':
        style.theme_use('clam')
    style.configure('.', background=p.surface, foreground=p.ink, font=('Segoe UI',10),
                    bordercolor=p.line, lightcolor=p.surface, darkcolor=p.line,
                    troughcolor=p.panel, selectbackground=p.selected, selectforeground=p.ink)
    style.configure('PageTitle.TLabel', font=('Segoe UI',23,'bold'))
    style.configure('Empty.TFrame', background=p.panel)
    style.configure('TButton', background=p.surface, foreground=p.ink, padding=(12,8), borderwidth=0)
    rounded_buttons(root,style,'TButton',p.inset,p.selected,p.panel)
    style.map('TButton', background=[('disabled',p.surface),('active',p.surface)],
              foreground=[('disabled',p.muted)])
    for name, bg, fg, hover in [('Accent',p.accent,p.on_accent,p.hover),
                                ('Success',p.success_bg,p.success,p.success_bg),
                                ('Danger',p.danger_bg,p.danger,p.danger_bg)]:
        name += '.TButton'
        rounded_buttons(root,style,name,bg,hover,p.panel)
        style.configure(name, background=p.surface, foreground=fg)
        style.map(name, foreground=[('disabled',p.muted),('active',fg)])
    for name in ('TEntry','TCombobox','TSpinbox'):
        style.configure(name, fieldbackground=p.surface, background=p.inset, foreground=p.ink,
                        insertcolor=p.ink, arrowcolor=p.ink, bordercolor=p.line, padding=7)
        style.map(name, fieldbackground=[('readonly',p.panel),('disabled',p.inset)],
                  foreground=[('readonly',p.ink),('disabled',p.muted)])
    style.configure('Treeview', background=p.surface, fieldbackground=p.surface, foreground=p.ink,
                    rowheight=33 if appearance.compact else 43, borderwidth=1)
    style.configure('Treeview.Heading', background=p.panel, foreground=p.muted, borderwidth=0,
                    padding=(8,8 if appearance.compact else 12), font=('Segoe UI',9,'bold'))
    style.map('Treeview', background=[('selected',p.selected)], foreground=[('selected',p.ink)])
    for name in ('TCheckbutton','TRadiobutton'):
        style.map(name,background=[('active',p.panel)],indicatorbackground=[('selected',p.accent),('!selected',p.surface)],
                  indicatorforeground=[('selected',p.on_accent)])
    style.configure('TScrollbar', background=p.inset, arrowcolor=p.muted, bordercolor=p.panel)
    style.map('TScrollbar', background=[('active',p.line),('pressed',p.line)])
    style.configure('TNotebook.Tab', background=p.panel, foreground=p.muted, padding=(12,7))
    style.map('TNotebook.Tab', background=[('selected',p.selected)],foreground=[('selected',p.ink)])
    # Option database also covers the Tcl-created dropdown list and future text editors.
    for kind in ('Text','Listbox','Menu','Toplevel'):
        options = {'background':p.surface}
        if kind != 'Toplevel':
            options['foreground'] = p.ink
        if kind in ('Text','Listbox'):
            options.update(selectBackground=p.selected,selectForeground=p.ink)
        if kind == 'Text':
            options['insertBackground'] = p.ink
        if kind == 'Menu':
            options.update(activeBackground=p.selected,activeForeground=p.ink)
        for name, value in options.items():
            root.option_add(f'*{kind}.{name}', value)
    # Translate explicit widget options in open windows without recreating controls or losing edits.
    colors = {value:getattr(p,key) for key,value in previous.items()}
    def recolor(widget):
        for option in ('background','foreground','activebackground','activeforeground','selectbackground',
                       'selectforeground','insertbackground','selectcolor','highlightbackground','highlightcolor',
                       'disabledforeground'):
            if option in widget.keys():
                current = str(widget.cget(option))
                if current in colors and current != colors[current]:
                    widget.configure(**{option:colors[current]})
        if isinstance(widget, ttk.Treeview):
            for tag in widget.tk.splitlist(widget.tk.call(widget,'tag','names')):
                overrides = {key:colors[value] for key in ('background','foreground')
                             if (value:=str(widget.tag_configure(tag,key))) in colors}
                if overrides:
                    widget.tag_configure(tag,**overrides)
        for child in widget.winfo_children():
            recolor(child)
    if previous != asdict(p):
        recolor(root)
        from .fingerprint_controls import styles, refresh_switch_images
        if 'FpLight.Entry.field' in style.element_names():
            styles(root)
        for window in root.winfo_children():
            if hasattr(window,'_fingerprint_switch_images'):
                refresh_switch_images(window)
    root.configure(bg=p.surface)

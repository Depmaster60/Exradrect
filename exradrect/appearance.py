"""Appearance preferences and the shared Tk/ttk palette for the manager."""
from dataclasses import asdict, dataclass, replace
import json
import math
import re
import tkinter as tk
from tkinter import ttk



@dataclass
class Palette:
    surface: str = '#ffffff'
    panel: str = '#f8f8f9'
    inset: str = '#f1f1f3'
    ink: str = '#19191c'
    muted: str = '#66666e'
    line: str = '#e2e2e6'
    accent: str = '#1b1b1e'
    hover: str = '#343439'
    on_accent: str = '#ffffff'
    selected: str = '#e6e6e9'
    nav: str = '#fbfbfc'
    nav_text: str = '#424247'
    nav_active: str = '#e9e9ed'
    success: str = '#187444'
    success_bg: str = '#e6f4e9'
    danger: str = '#b33238'
    danger_bg: str = '#fbe9e9'
    warning: str = '#925d0b'


LIGHT = Palette()
DARK = Palette(surface='#090909', panel='#101011', inset='#1b1b1d', ink='#fafafa',
               muted='#a4a4aa', line='#2c2c2f', accent='#f5f5f6', hover='#dcdce0',
               on_accent='#101012', selected='#303033', nav='#0d0d0e', nav_text='#ceced2',
               nav_active='#252527', success='#74ce88', success_bg='#193024',
               danger='#f18785', danger_bg='#3b2021', warning='#eabd65')


@dataclass(frozen=True)
class Appearance:
    theme: str = 'dark'
    compact: bool = False
    summary: bool = True
    accent: str = 'mono'
    language: str = 'ru'
    zoom: int = 100

    @classmethod
    def load(cls, path):
        try:
            if path.stat().st_size>4*1024*1024:return cls()
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            if not isinstance(data, dict):
                return cls()
            accent = data.get('accent')
            return cls(data.get('theme') if data.get('theme') in ('dark','system') else 'light',
                       data.get('compact') is True, data.get('summary') is not False,
                       accent if accent in ('mono','iris','ocean','berry') or re.fullmatch(r'#[0-9a-fA-F]{6}',str(accent)) else 'mono',
                       data.get('language') if data.get('language') in ('en','system') else 'ru',
                       data.get('zoom') if data.get('zoom') in (80,90,100,110,125,150) else 100)
        except (ValueError, OSError):
            return cls()

    def save(self, path):
        from .manager_settings import ManagerSettings
        ManagerSettings.load(path).save(path,self)


def palette(widget):
    return getattr(widget._root(), 'exradrect_palette', LIGHT)


def rounded_element(root, style, name, normal, hover, disabled):
    """Stretch the center of a small rounded tile while keeping its corners intact."""
    tiles = getattr(root, '_button_tiles', {})
    element = name + '.rounded'
    if element not in tiles:
        tiles[element] = [tk.PhotoImage(master=root,width=88,height=36) for _ in range(3)]
        base, active, off = tiles[element]
        style.element_create(element,'image',base,('disabled',off),('active',active),
                             border=8,padding=0,width=1,height=1,sticky='nsew')
        root._button_tiles = tiles
    for image, color in zip(tiles[element], (normal,hover,disabled)):
        for y in range(36):
            dy = max(0, 8-y, y-27)
            inset = 8-int(math.sqrt(64-dy*dy))
            image.put(color,to=(inset,y,88-inset,y+1))
    return element


def rounded_buttons(root, style, name, normal, hover, disabled):
    element = rounded_element(root, style, name, normal, hover, disabled)
    style.layout(name, [(element, {'sticky':'nsew','children':[
        ('Button.focus',{'sticky':'nsew','children':[
            ('Button.padding',{'sticky':'nsew','children':[('Button.label',{'sticky':'nsew'})]})
        ]})
    ]})])


def apply_theme(root, appearance):
    from .windows_settings import dark_mode
    dark = dark_mode() if appearance.theme=='system' else appearance.theme=='dark'
    target = DARK if dark else LIGHT
    if not hasattr(root,'_original_scaling'):
        root._original_scaling = float(root.tk.call('tk','scaling'))
    root.tk.call('tk','scaling',root._original_scaling*appearance.zoom/100)
    if appearance.accent.startswith('#'):
        color=appearance.accent
        rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
        lum=sum(weight*(v/12.92 if v<=0.04045 else ((v+.055)/1.055)**2.4) for weight,v in zip((.2126,.7152,.0722),rgb))
        target=replace(target,accent=color,hover=color,on_accent='#101010' if lum>.18 else '#ffffff')
    elif appearance.accent != 'mono':
        pairs = {
            ('iris','light'): ('#6641bd','#53339f','#e7defb'),
            ('iris','dark'): ('#b696ff','#caafff','#443557'),
            ('ocean','light'): ('#166879','#115566','#d9eff1'),
            ('ocean','dark'): ('#89dce9','#b5edf4','#24444c'),
            ('berry','light'): ('#994571','#7e325c','#f6e0ec'),
            ('berry','dark'): ('#f2a8cd','#fac4de','#4d3144'),
        }
        accent, hover, selection = pairs[appearance.accent,'dark' if dark else 'light']
        target = replace(target, accent=accent, hover=hover, selected=selection)
    p = palette(root)
    previous = asdict(p)
    if p is LIGHT:
        p = root.exradrect_palette = replace(target)
    else:
        vars(p).update(asdict(target))
    from .ui_components import theme_icons
    theme_icons(root, dark, p.on_accent == '#ffffff')
    style = ttk.Style(root)
    if style.theme_use() != 'clam':
        style.theme_use('clam')
    style.configure('.', background=p.surface, foreground=p.ink, font=('Segoe UI',10),
                    bordercolor=p.line, lightcolor=p.surface, darkcolor=p.line,
                    troughcolor=p.panel, selectbackground=p.selected, selectforeground=p.ink)
    style.configure('Settings.TNotebook',tabposition='wn',tabmargins=(0,0,10,0),borderwidth=0)
    tab='Settings.TNotebook.Tab'
    if not hasattr(root,'_settings_tab_tiles'):
        root._settings_tab_tiles=[tk.PhotoImage(master=root,width=12,height=12) for _ in range(3)]
        idle,chosen,over=root._settings_tab_tiles
        style.element_create('SettingsTab.surface','image',idle,('selected',chosen),('active',over),
                             border=(4,1,1,1),sticky='nsew')
    for tile,color in zip(root._settings_tab_tiles,(p.surface,p.selected,p.inset)):
        tile.put(color,to=(0,0,12,12))
    root._settings_tab_tiles[1].put(p.accent,to=(0,0,3,12))
    style.layout(tab,[('SettingsTab.surface',{'sticky':'nsew','children':[
        ('Notebook.padding',{'sticky':'nsew','children':[('Notebook.label',{'sticky':'w'})]})]})])
    style.configure(tab,width=15,anchor='w',padding=(10,7),borderwidth=0,background=p.surface,
                    foreground=p.muted,focuscolor=p.selected)
    style.map(tab,background=[('selected',p.selected),('active',p.inset)],
              foreground=[('disabled',p.muted),('selected',p.ink),('active',p.ink)],
              expand=[('selected',(0,0,0,0))])
    style.configure('PageTitle.TLabel', font=('Segoe UI Semibold',16))
    style.configure('Section.TLabel', font=('Segoe UI Semibold',11))
    style.configure('Muted.TLabel', foreground=p.muted, font=('Segoe UI',9))
    style.configure('DialogIcon.TLabel', background=p.inset)
    style.configure('Rule.TSeparator', background=p.line, borderwidth=0)
    style.configure('Empty.TFrame', background=p.surface)
    style.configure('TButton', background=p.surface, foreground=p.ink, padding=(11,7), borderwidth=0, width=0)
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
    for name, base, active, padding in (
        ('Rail.TButton',p.nav,p.nav_active,7), ('CurrentRail.TButton',p.nav_active,p.selected,7),
        ('GhostIcon.TButton',p.surface,p.inset,5), ('Row.TButton',p.inset,p.selected,5),
        ('StopRow.TButton',p.danger_bg,p.selected,5),
        ('Dock.TButton',p.inset,p.selected,(10,6)),
    ):
        rounded_buttons(root,style,name,base,active,p.panel)
        style.configure(name, background=p.nav if 'Rail' in name else p.surface, padding=padding, width=0)
    menu = rounded_element(root, style, 'Tool.TMenubutton', p.inset, p.selected, p.panel)
    style.layout('Tool.TMenubutton',[(menu,{'sticky':'nsew','children':[
        ('Menubutton.padding',{'sticky':'nsew','children':[('Menubutton.label',{'sticky':'nswe'})]})
    ]})])
    style.configure('Tool.TMenubutton',padding=(10,7),width=0,foreground=p.ink)
    search = rounded_element(root, style, 'Search.TFrame', p.inset, p.inset, p.inset)
    style.layout('Search.TFrame', [(search, {'sticky':'nsew'})])
    style.configure('Search.TFrame',background=p.surface)
    dock = rounded_element(root, style, 'Dock.TFrame', p.inset, p.inset, p.inset)
    style.layout('Dock.TFrame', [(dock, {'sticky':'nsew'})])
    style.configure('Dock.TFrame',background=p.surface)
    style.configure('Search.TLabel',background=p.inset)
    style.layout('Search.TEntry',[('Entry.padding',{'sticky':'nsew','children':[
        ('Entry.textarea',{'sticky':'nsew'})]})])
    style.configure('Search.TEntry', fieldbackground=p.inset, background=p.inset, foreground=p.ink,
                    insertcolor=p.ink, padding=(2,3), borderwidth=0)
    for name in ('TEntry','TCombobox','TSpinbox'):
        style.configure(name, fieldbackground=p.surface, background=p.inset, foreground=p.ink,
                        insertcolor=p.ink, arrowcolor=p.ink, bordercolor=p.line, padding=7)
        style.map(name, fieldbackground=[('readonly',p.panel),('disabled',p.inset)],
                  foreground=[('readonly',p.ink),('disabled',p.muted)])
    style.configure('Treeview', background=p.surface, fieldbackground=p.surface, foreground=p.ink,
                    rowheight=round((33 if appearance.compact else 42)*appearance.zoom/100), borderwidth=0, relief='flat')
    style.configure('Treeview.Heading', background=p.inset, foreground=p.muted, borderwidth=0,
                    padding=(6,7 if appearance.compact else 9), font=('Segoe UI Semibold',9))
    style.layout('Treeview',[('Treeview.treearea', {'sticky':'nswe'})])
    style.map('Treeview.Heading', background=[('active',p.selected)])
    style.map('Treeview', background=[('selected',p.selected)], foreground=[('selected',p.ink)])
    for name in ('TCheckbutton','TRadiobutton'):
        style.map(name,background=[('active',p.panel)],indicatorbackground=[('selected',p.accent),('!selected',p.surface)],
                  indicatorforeground=[('selected',p.on_accent)])
    style.configure('TScrollbar', background=p.line, arrowcolor=p.muted, bordercolor=p.surface, arrowsize=10)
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
    colors = {value:getattr(p,key) for key,value in reversed(list(previous.items()))}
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

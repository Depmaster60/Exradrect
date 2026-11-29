"""Native controls shared by the workspace, entity pages and dialogs."""
from pathlib import Path
import tkinter as tk
from tkinter import font, ttk

from .appearance import palette
from .entry_edit import install_entry_editing

# Columns of the Lucide atlas. Rows contain 16, 20, 24 and 32 px glyphs in each tone.
_GLYPHS = (
    'user-round', 'wifi', 'folder-open', 'puzzle', 'layers', 'trash', 'users-round',
    'settings', 'circle-question-mark', 'plus', 'zap', 'search', 'list-filter',
    'arrow-down-up', 'sliders-horizontal', 'ellipsis', 'play', 'square', 'info',
    'upload', 'download', 'rotate-ccw', 'panels-top-left', 'chevron-down',
    'chevron-right', 'folder-plus', 'pencil', 'x', 'tag', 'check', 'globe',
    'monitor', 'copy', 'archive', 'folder', 'list',
)
_SIZES = (16, 20, 24, 32)


def _paint(root, key, image):
    name, size, inverse = key
    white = getattr(root, '_ui_primary_light', not root._ui_dark) if inverse else root._ui_dark
    x = _GLYPHS.index(name) * 32
    y = (_SIZES.index(size) + (4 if white else 0)) * 32
    root.tk.call(str(image), 'copy', str(root._ui_atlas), '-from', x, y, x + size, y + size,
                 '-compositingrule', 'set')


def theme_icons(root, dark, primary_light=None):
    root._ui_dark = dark
    root._ui_primary_light = not dark if primary_light is None else primary_light
    for key, image in getattr(root, '_ui_images', {}).items():
        _paint(root, key, image)


def icon(widget, name, size=16, *, inverse=False):
    root = widget._root()
    if not hasattr(root, '_ui_atlas'):
        root._ui_atlas = tk.PhotoImage(master=root, file=Path(__file__).with_name('assets')/'ui-icons.png')
        root._ui_images = {}
        if not hasattr(root, '_ui_dark'):
            root._ui_dark = False
    pixels = size * float(root.tk.call('tk', 'scaling')) * 0.75
    key = (name, min(_SIZES, key=lambda n: abs(n-pixels)), inverse)
    if key not in root._ui_images:
        image = tk.PhotoImage(master=root, width=key[1], height=key[1])
        _paint(root, key, image)
        root._ui_images[key] = image
    return root._ui_images[key]


def hint(widget, text):
    """A label for icon-only controls, also available on keyboard focus."""
    timer = None
    popup = None

    def hide(_=None):
        nonlocal timer, popup
        if timer is not None:
            widget.after_cancel(timer)
            timer = None
        if popup is not None:
            popup.destroy()
            popup = None

    def show():
        nonlocal popup, timer
        timer = None
        if not widget.winfo_ismapped():
            return
        popup = tk.Toplevel(widget, takefocus=False)
        popup.withdraw()
        popup.overrideredirect(True)
        p = palette(widget)
        tk.Label(popup, text=text() if callable(text) else text, background=p.ink, foreground=p.surface,
                 padx=10, pady=5, font=('Segoe UI',9)).pack()
        popup.update_idletasks()
        x = min(widget.winfo_rootx()+8, widget.winfo_screenwidth()-popup.winfo_reqwidth())
        y = widget.winfo_rooty()+widget.winfo_height()+3
        if y+popup.winfo_reqheight() > widget.winfo_screenheight():
            y = widget.winfo_rooty()-popup.winfo_reqheight()
        popup.geometry(f'+{max(0,x)}+{max(0,y)}')
        popup.deiconify()
        popup.lift()

    def enter(_):
        nonlocal timer
        hide()
        timer = widget.after(480, show)

    for event in ('<Enter>', '<FocusIn>'):
        widget.bind(event, enter, add='+')
    for event in ('<Leave>', '<FocusOut>', '<ButtonPress-1>', '<Unmap>', '<Destroy>'):
        widget.bind(event, hide, add='+')


def tool_button(parent, text, glyph, command, *, primary=False, only_icon=False,
                style=None, size=16):
    button = ttk.Button(parent, text=text, command=command,
                        image=icon(parent, glyph, size, inverse=primary),
                        compound='image' if only_icon else 'left', cursor='hand2',
                        style=style or ('Accent.TButton' if primary else 'TButton'))
    if only_icon:
        hint(button, text)
    return button


def tool_menu(parent, text, glyph, menu):
    return ttk.Menubutton(parent, text=text, image=icon(parent, glyph), compound='left',
                          menu=menu, cursor='hand2', style='Tool.TMenubutton')


class SearchBox(ttk.Frame):
    def __init__(self, parent, variable, label, *, width=20):
        super().__init__(parent, style='Search.TFrame', padding=(10,4,8,4))
        p = palette(self)
        self.variable = variable
        ttk.Label(self, image=icon(self,'search'), style='Search.TLabel').pack(side='left', padx=(0,7))
        self.entry = ttk.Entry(self, textvariable=variable, width=width, style='Search.TEntry')
        self.entry.pack(side='left', fill='x', expand=True)
        install_entry_editing(self.entry)
        self.placeholder = tk.Label(self.entry, text=label, bg=p.inset, fg=p.muted,
                                    cursor='xterm', bd=0, padx=0, font=('Segoe UI',10))
        self.placeholder.bind('<Button-1>', lambda _: self.entry.focus_set())
        self.entry.bind('<FocusIn>', self.sync, add='+')
        self.entry.bind('<FocusOut>', self.sync, add='+')
        self.entry.bind('<Escape>', self.clear)
        self.trace = variable.trace_add('write', self.sync)
        self.bind('<Destroy>', self.dispose)
        self.sync()

    def sync(self, *_):
        if self.variable.get() or self.focus_get() is self.entry:
            self.placeholder.place_forget()
        else:
            self.placeholder.place(x=2, rely=.5, anchor='w')

    def clear(self, _):
        self.variable.set('')
        return 'break'

    def dispose(self, _):
        self.variable.trace_remove('write', self.trace)


class GroupTabs(tk.Frame):
    """Fit group tabs to the space left by search and the create buttons."""
    def __init__(self, parent, select, menu, translate):
        super().__init__(parent, bg=palette(parent).surface, width=1, height=42)
        self.pack_propagate(False)
        self.select = select
        self.menu = menu
        self.tr = translate
        self.groups = []
        self.current = None
        self.signature = None
        self.tabfont = font.Font(self, family='Segoe UI', size=10)
        self.bind('<Configure>', self.draw)

    def set_groups(self, groups, current):
        self.groups, self.current = groups, current
        self.draw()

    def draw(self, _=None):
        if not self.groups:
            return
        p = palette(self)
        available = self.winfo_width()
        if available < 2:
            return
        # Keep the current group reachable even when earlier tabs overflow.
        tabs = []
        used = 0
        active = None
        for key, name, count, color in self.groups:
            short = name if len(name) <= 18 else name[:17]+'…'
            label = f'{short}  {count}'
            width = self.tabfont.measure(label) + 26
            tab = (key, label, width, color)
            if key == self.current:
                active = tab
            if used + width <= available:
                tabs.append(tab)
            used += width
        overflow = len(tabs) < len(self.groups)
        if overflow:
            budget = max(0, available - 36)
            if active is not None and active not in tabs:
                tabs.append(active)
            while len(tabs) > 1 and sum(tab[2] for tab in tabs) > budget:
                tabs.pop(-2 if tabs[-1] == active else -1)
        signature = (tuple(tabs), self.current, overflow, p.surface, p.accent)
        if self.signature == signature:
            return
        self.signature = signature
        for child in self.winfo_children():
            child.destroy()
        if overflow:
            more = tool_button(self,self.tr('Все группы'),'chevron-down',
                               lambda:self.menu(more),only_icon=True,style='GhostIcon.TButton')
            more.pack(side='right')
        for key, label, width, color in tabs:
            selected = key == self.current
            frame = tk.Frame(self, bg=p.surface)
            frame.pack(side='left', fill='y', padx=(0,4))
            button = tk.Button(frame, text=label, command=lambda value=key:self.select(value),
                               bg=p.surface, fg=p.ink if selected else p.muted, bd=0,
                               highlightthickness=1, highlightbackground=p.surface, highlightcolor=p.accent,
                               relief='flat', padx=8, cursor='hand2',
                               activebackground=p.panel, activeforeground=p.ink, font=self.tabfont)
            tk.Frame(frame, height=2, bg=(color or p.accent) if selected else p.surface).pack(side='bottom',fill='x',padx=8)
            button.pack(fill='both', expand=True)


def dialog_heading(parent, title, glyph, subtitle=None):
    bar = ttk.Frame(parent)
    bar.pack(fill='x', pady=(0,16))
    ttk.Label(bar, image=icon(bar,glyph,24), style='DialogIcon.TLabel',
              padding=8).pack(side='left', padx=(0,12))
    labels = ttk.Frame(bar)
    labels.pack(side='left', fill='x', expand=True)
    ttk.Label(labels, text=title, style='PageTitle.TLabel').pack(anchor='w')
    if subtitle:
        ttk.Label(labels, text=subtitle, style='Muted.TLabel', wraplength=420).pack(anchor='w')


def center_dialog(dialog, parent):
    def center():
        if dialog.winfo_exists() and parent.winfo_viewable():
            dialog.tk.call('tk::PlaceWindow', str(dialog), 'widget', str(parent))
    dialog.after_idle(center)

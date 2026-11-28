"""Light, compact fingerprint form controls; no changes to the workspace theme."""
import tkinter as tk
from tkinter import ttk

from .appearance import palette


def tooltip(widget,text):
    p = palette(widget)
    popup=[None]
    def hide(_=None):
        if popup[0]:popup[0].destroy();popup[0]=None
    def show(_):
        hide();w=tk.Toplevel(widget);popup[0]=w;w.overrideredirect(True)
        w.geometry('+%d+%d'%(widget.winfo_rootx(),widget.winfo_rooty()+widget.winfo_height()+6))
        tk.Label(w,text=text,bg=p.ink,fg=p.surface,wraplength=350,justify='left',padx=12,pady=9,font=('Segoe UI',9)).pack()
    widget.bind('<Enter>',show,add='+');widget.bind('<Leave>',hide,add='+');widget.bind('<Destroy>',hide,add='+')


class Segments(tk.Frame):
    def __init__(self,parent,variable,options,tooltips=None):
        p = palette(parent)
        super().__init__(parent,bg=p.panel,padx=3,pady=3)
        self.buttons={};self.variable=variable
        for item in options:
            value,text,*reason=item
            button=tk.Button(self,text=text,font=('Segoe UI',10),relief='flat',bd=0,padx=12,pady=8,
                command=lambda v=value:variable.set(v),cursor='hand2',takefocus=True)
            button.pack(side='left',padx=1);self.buttons[value]=button
            if reason:button.configure(state='disabled',disabledforeground=p.muted)
            hint=reason[0] if reason else (tooltips or {}).get(value)
            if hint:tooltip(button,hint)
        variable.trace_add('write',self.refresh);self.refresh()

    def refresh(self,*_):
        p = palette(self)
        if not self.winfo_exists():return
        for value,button in self.buttons.items():
            selected=self.variable.get()==value
            button.configure(bg=p.surface if selected else p.panel,fg=p.accent if selected else p.ink,activebackground=p.surface,activeforeground=p.accent)


def switch_images(root):
    if hasattr(root,'_fingerprint_switch_images'):return root._fingerprint_switch_images
    root._fingerprint_switch_images = [tk.PhotoImage(master=root,width=36,height=20) for _ in range(2)]
    refresh_switch_images(root)
    return root._fingerprint_switch_images


def refresh_switch_images(root):
    p = palette(root)
    for selected, image in enumerate(root._fingerprint_switch_images):
        for y in range(20):
            for x in range(36):
                inside=(10<=x<=25) or (x-10)**2+(y-10)**2<=81 or (x-25)**2+(y-10)**2<=81
                if not inside:continue
                color=p.accent if selected else p.line
                if (x-(26 if selected else 10))**2+(y-10)**2<=49:color=p.on_accent if selected else p.surface
                image.put(color,(x,y))


def switch(parent,text,variable,reason=None):
    p = palette(parent)
    images=switch_images(parent.winfo_toplevel())
    widget=tk.Checkbutton(parent,text=text,variable=variable,indicatoron=False,image=images[0],selectimage=images[1],compound='left',
        bg=p.surface,fg=p.ink,selectcolor=p.surface,activebackground=p.surface,activeforeground=p.accent,relief='flat',bd=0,
        highlightthickness=0,padx=3,pady=5,font=('Segoe UI',10),cursor='hand2')
    if reason:widget.configure(state='disabled',disabledforeground=p.muted);tooltip(widget,reason)
    return widget


def styles(root):
    p = palette(root)
    style=ttk.Style(root)
    for target,source in [('FpLight.Entry.field','Entry.field'),('FpLight.Notebook.client','Notebook.client'),('FpLight.Notebook.tab','Notebook.tab')]:
        if target not in style.element_names():style.element_create(target,'from','clam',source)
    style.layout('FpLight.TEntry',[('FpLight.Entry.field',{'sticky':'nswe','children':[('Entry.padding',{'sticky':'nswe','children':[('Entry.textarea',{'sticky':'nswe'})]})]})])
    style.configure('FpLight.TEntry',fieldbackground=p.surface,foreground=p.ink,insertcolor=p.ink,bordercolor=p.line,lightcolor=p.surface,darkcolor=p.surface,padding=9)
    style.configure('FpLight.TCombobox',fieldbackground=p.surface,foreground=p.ink,padding=8,bordercolor=p.line,arrowcolor=p.accent)
    style.map('FpLight.TCombobox',fieldbackground=[('readonly',p.surface)],foreground=[('readonly',p.ink)])
    style.layout('FpLight.TNotebook',[('FpLight.Notebook.client',{'sticky':'nswe'})])
    style.layout('FpLight.TNotebook.Tab',[('FpLight.Notebook.tab',{'sticky':'nswe','children':[('Notebook.padding',{'sticky':'nswe','children':[('Notebook.label',{'sticky':''})]})]})])
    style.configure('FpLight.TNotebook',background=p.surface,borderwidth=0)
    style.configure('FpLight.TNotebook.Tab',background=p.surface,foreground=p.muted,padding=(20,12),font=('Segoe UI',10,'bold'))
    style.map('FpLight.TNotebook.Tab',foreground=[('selected',p.accent)],background=[('selected',p.surface)])
    style.configure('FpLight.TButton',background=p.surface,foreground=p.accent,bordercolor=p.line,padding=(12,8))
    style.map('FpLight.TButton',background=[('active',p.selected)])

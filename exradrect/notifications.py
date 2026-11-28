"""A transient workspace notice bound to the same status as the footer."""
from tkinter import ttk
from .appearance import palette


class Notice(ttk.Label):
    def __init__(self,parent,message):
        super().__init__(parent,padding=(16,10),wraplength=370,justify='left')
        self.message=message
        self.timer=None
        self.trace=message.trace_add('write',self.show)
        self.bind('<Button-1>',self.hide)
        self.bind('<Destroy>',self.dispose)

    def show(self,*_):
        self.hide()
        value=self.message.get()
        if value:
            colors=palette(self)
            self.configure(text=value,background=colors.selected,foreground=colors.ink)
            self.lift()
            self.slide(0)

    def slide(self,step):
        self.place(relx=1,x=-18,y=56+2*step,anchor='ne')
        self.timer=(self.after(20,self.slide,step+1) if step<4 else self.after(3600,self.hide))

    def hide(self,_=None):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer=None
        self.place_forget()

    def dispose(self,_):
        if self.timer is not None:self.after_cancel(self.timer)
        self.message.trace_remove('write',self.trace)

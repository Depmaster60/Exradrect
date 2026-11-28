"""Compact live profile counts in the workspace status bar."""
from collections import Counter
import tkinter as tk
from tkinter import font

from .appearance import palette


class ProfileSummary(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent,height=23,width=1,highlightthickness=0,takefocus=False)
        self.counts = (0,0,0,0)
        self.typeface = font.Font(self,family='Segoe UI',size=9)
        self.draw()

    def update_counts(self, rows):
        states = Counter(row['state'] for row in rows)
        attention = states['error']+states['recovery']+states['purging']
        pending = len(rows)-states['running']-states['stopped']-attention
        counts = (states['running'],states['stopped'],pending,attention)
        if counts != self.counts:
            self.counts = counts
            self.draw()

    def draw(self, _=None):
        p = palette(self)
        self.delete('all')
        tr = getattr(self._root(),'extrad_translate',str)
        x = 0
        for count,color,label in zip(self.counts,(p.success,p.muted,p.accent,p.warning),
                                     ('Работают','Остановлены','В процессе','Проверить')):
            if not count:
                continue
            text = f'{tr(label)} · {count}'
            self.create_oval(x+1,9,x+7,15,fill=color,outline='')
            self.create_text(x+12,12,anchor='w',text=text,font=self.typeface,fill=p.muted)
            x += self.typeface.measure(text)+27
        self.configure(width=max(1,x-10),background=p.surface)

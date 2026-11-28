"""Local profile counts for the workspace sidebar."""
from collections import Counter
import tkinter as tk
from .appearance import palette


class ProfileSummary(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, height=138, width=160, highlightthickness=0,
                         background=palette(parent).panel, takefocus=False)
        self.counts = (0, 0, 0, 0)
        self.bind('<Configure>', self.draw)

    def update_counts(self, rows):
        states = Counter(row['state'] for row in rows)
        attention = states['error']+states['recovery']+states['purging']
        pending = len(rows)-states['running']-states['stopped']-attention
        counts = (states['running'], states['stopped'], pending, attention)
        if counts != self.counts:
            self.counts = counts
            self.draw()

    def draw(self, event=None):
        p = palette(self)
        tr=getattr(self._root(),'extrad_translate',str)
        self.delete('all')
        self.configure(background=p.panel)
        width = self.winfo_width()
        self.create_line(0, 1, width, 1, fill=p.line)
        self.create_text(0, 18, anchor='w', fill=p.ink, text=tr('Состояние профилей'), font=('Segoe UI',10,'bold'))
        bounds = (4, 53, 60, 109)
        total = sum(self.counts)
        self.create_oval(*bounds, outline=p.line, width=5)
        start = 90
        for index, (value, color, label) in enumerate(zip(self.counts, (p.success,p.accent,p.muted,p.warning),
                                                          ('Работают','Остановлены','В процессе','Проверить'))):
            if value:
                angle = 360*value/total
                if value == total:
                    self.create_oval(*bounds, outline=color, width=5)
                else:
                    self.create_arc(*bounds, start=start, extent=-angle, style='arc', outline=color, width=5)
                start -= angle
            y = 46+index*23
            self.create_oval(72,y-3,78,y+3,fill=color,outline='')
            self.create_text(83,y,anchor='w',text=tr(label),fill=p.muted,font=('Segoe UI',8))
            self.create_text(width-2,y,anchor='e',text=str(value),fill=p.ink,font=('Segoe UI',9,'bold'))
        self.create_text(32,81,text=str(total),fill=p.ink,font=('Segoe UI',12,'bold'))

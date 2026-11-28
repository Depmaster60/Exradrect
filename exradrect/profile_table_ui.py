"""Clickable row controls for the visible part of the native profile table."""
import tkinter as tk
from tkinter import font, ttk

from .appearance import palette
from .ui_components import hint, icon


def column_at(table, x):
    display_id = table.identify_column(x)
    return table.column(display_id, 'id') if display_id and display_id != '#0' else None


class ProfileRow:
    def __init__(self, owner):
        self.owner = owner
        self.table = owner.table
        self.uid = ''
        self.action = ttk.Button(self.table, style='Row.TButton', compound='image', takefocus=False,
                                 cursor='hand2', command=lambda:owner.activate(self.uid))
        self.more = ttk.Button(self.table, image=icon(self.table,'ellipsis'), compound='image',
                               style='GhostIcon.TButton', takefocus=False, cursor='hand2',
                               command=lambda:owner.open_menu(self.uid, self.more))
        hint(self.action,lambda:self.action.cget('text'))
        hint(self.more,lambda:self.more.cget('text'))
        self.status = self.cell()
        self.tags = self.cell()
        self.signature = None

    def cell(self):
        cell = tk.Canvas(self.table, borderwidth=0, highlightthickness=0, takefocus=False)
        def forward(event, sequence):
            options = dict(x=event.x_root-self.table.winfo_rootx(),
                           y=event.y_root-self.table.winfo_rooty(), state=event.state, time=event.time)
            if sequence=='<MouseWheel>':
                options['delta']=event.delta
            self.table.event_generate(sequence, **options)
            return 'break'
        for sequence in ('<ButtonPress-1>', '<ButtonRelease-1>', '<ButtonPress-3>', '<MouseWheel>'):
            cell.bind(sequence, lambda event, seq=sequence:forward(event,seq))
        return cell

    def hide(self):
        self.uid = ''
        self.signature = None
        for widget in (self.action,self.more,self.status,self.tags):
            widget.place_forget()

    def render(self, uid, selected):
        t = self.table
        p = palette(t)
        action, label, chips = self.owner.data[uid]
        boxes = [t.bbox(uid, col) for col in ('action','menu','state','tags')]
        signature = (uid,t.set(uid,'name'),tuple(boxes),action,label,chips,selected,p.surface,p.selected)
        if signature == self.signature:
            return
        self.signature = signature
        self.uid = uid
        bg = p.selected if selected else p.surface
        for widget, box in zip((self.action,self.more),boxes[:2]):
            if not box or (widget is self.action and not action):
                widget.place_forget()
                continue
            x,y,w,h = box
            side = min(h-6, 32, w-2)
            widget.place(x=x+(w-side)//2, y=y+(h-side)//2, width=side, height=side)
        if action:
            stopped = action=='play'
            title = {'play':'Запустить', 'stop':'Закрыть', 'cancel':'Отменить'}[action]
            self.action.configure(image=icon(t,'play' if stopped else 'square'),
                                  text=self.owner.tr(title)+' · '+t.set(uid,'name'),
                                  style='Row.TButton' if stopped else 'StopRow.TButton')
        self.more.configure(text=self.owner.tr('Действия профиля')+' · '+t.set(uid,'name'))
        for cell, box in zip((self.status,self.tags),boxes[2:]):
            if not box:
                cell.place_forget()
                continue
            x,y,w,h = box
            cell.configure(background=bg)
            cell.place(x=x,y=y,width=w,height=h)
            cell.delete('all')
            mid = h//2
            if cell is self.status:
                tone = {'running':p.success,'stopped':p.muted,'error':p.danger,
                        'purging':p.danger}.get(label,p.warning)
                state_text = self.owner.tr('Ожидание запуска…') if action=='cancel' else t.set(uid,'state')
                cell.create_oval(5,mid-3,11,mid+3,fill=p.warning if action=='cancel' else tone,outline='')
                cell.create_text(18,mid,anchor='w',fill=p.ink,text=state_text,font=self.owner.normal)
            elif chips:
                left = 3
                for index, chip in enumerate(chips):
                    width = self.owner.small.measure(chip)+16
                    if left+width > w-4:
                        cell.create_text(left+3,mid,anchor='w',text=f'+{len(chips)-index}',
                                         font=self.owner.small,fill=p.muted)
                        break
                    # Rounded tag with a solid centre, sized to its text.
                    top, bottom = mid-10, mid+10
                    cell.create_polygon(left+5,top, left+width-5,top, left+width,top,
                                        left+width,bottom, left+width-5,bottom, left+5,bottom,
                                        left,bottom,left,top, smooth=True,fill=p.inset,outline='')
                    cell.create_text(left+width/2,mid,text=chip,font=self.owner.small,fill=p.ink)
                    left += width+4


class ProfileRowControls:
    def __init__(self, table, translate, activate, open_menu):
        self.table, self.tr, self.activate, self.open_menu = table, translate, activate, open_menu
        self.normal = font.Font(table, family='Segoe UI',size=10)
        self.small = font.Font(table, family='Segoe UI',size=9)
        self.data = {}
        self.rows = []
        self.pending = None
        for event in ('<Configure>', '<Map>', '<ButtonRelease-1>', '<B1-Motion>',
                      '<<TableViewport>>', '<<TreeviewSelect>>', '<<ThemeChanged>>'):
            table.bind(event, self.schedule, add='+')
        table.bind('<Destroy>', self.dispose, add='+')

    def schedule(self, _=None):
        if self.pending is None:
            self.pending = self.table.after_idle(self.draw)

    def draw(self):
        self.pending = None
        t = self.table
        if not t.winfo_ismapped():
            return
        height = t.winfo_height()
        step = max(1,int(ttk.Style(t).lookup('Treeview','rowheight'))//2)
        visible = {}
        for y in (*range(1,height,step), height-1):
            uid = t.identify_row(y)
            if uid in self.data:
                visible[uid] = None
        selected = set(t.selection())
        for index, uid in enumerate(visible):
            if index == len(self.rows):
                self.rows.append(ProfileRow(self))
            self.rows[index].render(uid, uid in selected)
        for row in self.rows[len(visible):]:
            if row.uid:
                row.hide()

    def dispose(self, _):
        if self.pending is not None:
            self.table.after_cancel(self.pending)
            self.pending = None

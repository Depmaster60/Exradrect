"""Real Tk dialogs against real storage through an in-process adapter, not TCP."""
import tempfile
import tkinter as tk
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from exradrect.team_store import TeamStore, TeamError
from exradrect.team_ui import TeamWindow


with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    db = TeamStore(Path(temp)/'team.sqlite')
    token = db.bootstrap()['token']
    def call(action, **data): return db.dispatch(token,action,data)
    pid = str(uuid.uuid4())
    call('create',id=pid,config={'name':'Original'})
    fence = call('acquire',id=pid)['fence']
    call('publish',id=pid,fence=fence,base_version=1,config={'name':'Latest'})
    try: call('publish',id=pid,fence=fence,base_version=1,config={'name':'Alternative'})
    except TeamError as exc: assert exc.code == 'version_conflict'
    call('release',id=pid,fence=fence)
    root = tk.Tk()
    try:
        team = TeamWindow(SimpleNamespace(root=root))
        team.client = SimpleNamespace(call=call)
        team.run = lambda operation, completed:completed(operation())
        team.table.insert('', 'end',iid=pid,values=(pid,2))
        team.table.selection_set(pid)
        for conflicts, selection, expected in [(False,'1','Original'),(True,'0','Alternative')]:
            team.versions(conflicts)
            root.update()
            dialog = next(w for w in team.window.winfo_children() if isinstance(w,tk.Toplevel))
            table = next(w for w in dialog.winfo_children() if w.winfo_class()=='Treeview')
            table.selection_set(selection)
            buttons = {w.cget('text'):w for w in dialog.winfo_children() if w.winfo_class()=='TButton'}
            buttons['Посмотреть изменения'].invoke()
            root.update()
            preview = next(w for w in dialog.winfo_children() if isinstance(w,tk.Text))
            assert expected in preview.get('1.0','end')
            with patch('exradrect.team_ui.messagebox.askyesno',return_value=True):
                buttons['Восстановить показанную версию'].invoke()
            assert call('get',id=pid)['config']['name']==expected
        assert call('get',id=pid)['version']==4
        assert len(call('history',id=pid))==4
    finally:
        root.destroy()
        db.close()
print('PASS: Tk history/conflict preview and restore through in-process server storage; TCP not tested')

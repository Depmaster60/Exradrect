"""Check optional device fields in a disposable profile through the real editor."""
import json
from pathlib import Path
import tempfile
import tkinter as tk

from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.store import Store


def button_labels(widget):
    for child in widget.winfo_children():
        if child.winfo_class() == 'Button':
            yield child.cget('text')
        yield from button_labels(child)


with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
    store = Store(folder)
    root = tk.Tk()
    try:
        pid = store.create_many([{'name': 'UI test'}])[0]
        app = App(root, store, Lifecycle(store, '', scanner=lambda: []), '')
        root.update()

        def open_editor():
            app.table.selection_set(pid)
            root.update()
            return app.fingerprint_window()

        editor = open_editor()
        labels = set(button_labels(editor))
        assert {'Windows 10', 'Windows 11'} <= labels
        assert not labels.intersection({'macOS', 'Linux', 'Android', 'iOS'})
        controls = editor.controls
        assert not controls['device_name_manual'].get() and not controls['mac_address_manual'].get()
        controls['device_name_manual'].set(True)
        controls['device_name'].set('WORKSTATION-01')
        controls['mac_address_manual'].set(True)
        controls['mac_address'].set('broken')
        try:
            controls['save']()
        except ValueError:
            pass
        else:
            raise AssertionError('Malformed MAC accepted')
        controls['mac_address'].set('02-aa-bb-cc-dd-ee')
        controls['save']()
        editor = open_editor()
        controls = editor.controls
        assert controls['mac_address'].get() == '02:AA:BB:CC:DD:EE'
        assert controls['device_name'].get() == 'WORKSTATION-01'
        assert not controls['enabled'].get()
        controls['device_name_manual'].set(False)
        controls['save']()
        saved = json.loads(store.get(pid)['config'])
        assert saved['device_name'] == '' and saved['mac_address'] == '02:AA:BB:CC:DD:EE'
        assert saved['environment'] == {}
        print('PASS: platform choices, manual device fields, validation, reopen, independent disable')
    finally:
        root.destroy()
        store.close()

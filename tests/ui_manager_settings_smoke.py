"""Exercise the settings window on disposable data, with OS dialogs replaced."""

import json
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from exradrect.appearance import Appearance
from exradrect.dashboard import App
from exradrect.lifecycle import Lifecycle
from exradrect.manager_settings import ManagerSettings
from exradrect.proxy_library import ProxyLibrary, parse_import
from exradrect.proxy_vault import load_proxy
from exradrect.store import Store
from exradrect.team_server import ManagedServer
from exradrect import settings_actions


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def button(widget, label):
    return next(w for w in descendants(widget) if isinstance(w, ttk.Button) and w.cget("text") == label)


def run(root, store):
    appearance = Appearance(language="en", theme="light")
    appearance.save(store.root / "appearance.json")
    (pid,) = store.create_many([{"name": "Test profile"}])
    app = App(root, store, Lifecycle(store, "", scanner=lambda: []), "")
    errors = []
    root.report_callback_exception = lambda kind, value, tb: errors.append(str(value))
    with (
        patch("tkinter.messagebox.showerror", side_effect=lambda title, msg, **_: errors.append(msg)),
        patch("exradrect.windows_settings.autostart", return_value=False),
    ):

        def open_settings():
            win = app.preferences_window()
            root.update()
            return win, win.editor

        win, prefs = open_settings()
        sections = [prefs.tabs.tab(t, "text") for t in prefs.tabs.tabs()]
        assert sections == [
            "Appearance",
            "Chromium",
            "Profiles",
            "Sound",
            "System",
            "Launch",
            "Network",
            "Privacy",
            "Integrations",
            "Maintenance",
        ], sections
        for tab in prefs.tabs.tabs():
            prefs.tabs.select(tab)
            root.update()
            assert prefs.tabs.winfo_ismapped()
        prefs.query.set("Record domains")
        root.update()
        assert prefs.tabs.tab(prefs.tabs.select(), "text") == "Privacy"
        prefs.query.set("")
        prefs.vars["route"].set("require")
        button(win, "Cancel").invoke()
        assert ManagerSettings.load(app.appearance_path).route == "allow"

        win, prefs = open_settings()
        prefs.theme.set("dark")
        prefs.accent.set("#ffffff")
        prefs.zoom.set("110")
        prefs.vars["route"].set("require")
        prefs.vars["delay_ms"].set("125")
        prefs.vars["default_dns"].set("tls://dns.example.test")
        prefs.domains.insert("end", "example.test\n")
        file = store.root / "hosts.txt"
        file.write_text("0.0.0.0 bücher.example # fixture\n", encoding="utf8")
        with patch("tkinter.filedialog.askopenfilename", return_value=str(file)):
            prefs.import_domains()
        button(win, "Save").invoke()
        root.update()
        saved = ManagerSettings.load(app.appearance_path)
        assert (
            saved.route == "require"
            and saved.delay_ms == 125
            and saved.default_dns == "tls://dns.example.test"
        )
        assert saved.block_domains == ("example.test", "xn--bcher-kva.example") and not root._ui_primary_light
        win, prefs = open_settings()
        assert prefs.accent.get() == "#ffffff" and prefs.zoom.get() == "110"
        with patch("exradrect.windows_settings.open_os_page") as panel:
            button(win, "Microphone").invoke()
            panel.assert_called_once_with("privacy-microphone")
        with patch.object(app.manager, "open_link") as page:
            button(prefs.profiles, "Open").invoke()
            page.assert_called_once_with(pid, browser_page="Настройки Chromium")
        with patch("exradrect.ui_sound.play") as play:
            button(win, "Play sample").invoke()
            assert play.call_args.kwargs == {"preview": True}

        logs = settings_actions.logs(app, win)
        assert pid in next(w for w in descendants(logs) if isinstance(w, tk.Text)).get("1.0", "end")
        logs.destroy()
        history = settings_actions.traffic(app, win)
        assert not next(w for w in descendants(history) if isinstance(w, ttk.Treeview)).get_children()
        history.destroy()
        archive = store.root / "profile-settings.extradcfg"
        with (
            patch("tkinter.filedialog.asksaveasfilename", return_value=str(archive)),
            patch("tkinter.simpledialog.askstring", return_value="correct-password"),
        ):
            button(win, "Export with password…").invoke()
        with (
            patch("tkinter.filedialog.askopenfilename", return_value=str(archive)),
            patch("tkinter.simpledialog.askstring", return_value="correct-password"),
            patch("tkinter.messagebox.askyesno", return_value=True),
        ):
            button(win, "Restore settings…").invoke()
        assert len(store.list()) == 2
        owner = store.root / "owner.key"
        with (
            patch("tkinter.filedialog.asksaveasfilename", return_value=str(owner)),
            patch("exradrect.team_server.ManagedServer", side_effect=lambda db: ManagedServer(db, 0)),
        ):
            button(win, "Start local server").invoke()
            assert owner.is_file() and app.manager.team.thread.is_alive()
            button(win, "Stop local server").invoke()
            assert app.manager.team is None
        button(win, "Cancel").invoke()

        library = ProxyLibrary(store)
        library.add(parse_import("socks5://user:fixture-password@[::1]:19001"))
        editor = app.editor()
        sources = next(
            w
            for w in descendants(editor)
            if isinstance(w, ttk.Combobox) and any("[::1]" in v for v in w.cget("values"))
        )
        sources.current(1)
        sources.event_generate("<<ComboboxSelected>>")
        button(editor, "Save").invoke()
        root.update()
        created = store.get(app.table.selection()[0])
        cfg = json.loads(created["config"])
        assert (
            cfg["proxy"]["host"] == "::1"
            and load_proxy(store, created["id"], cfg["proxy"]).username == "user"
        )
        incoming = "https://example.invalid/private/path?token=sensitive-fixture"
        app.manager.pick_link(incoming)
        picker = app.manager.links_dialog
        pick = next(w for w in descendants(picker) if isinstance(w,ttk.Combobox))
        accept = button(picker,"Open")
        assert pick.current() == -1 and accept.instate(["disabled"])
        for w in descendants(picker):
            if isinstance(w,ttk.Label):assert "sensitive-fixture" not in w.cget("text")
        pick.current(1)
        pick.event_generate("<<ComboboxSelected>>")
        with patch.object(app.manager,"open_link") as handoff:
            accept.invoke()
            assert handoff.call_args.args == (app.store.list()[1]["id"],incoming)
        assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        store = Store(folder)
        root = tk.Tk()
        try:
            run(root, store)
        finally:
            root.destroy()
            store.close()
    print(
        "PASS: ten English preferences sections, cancel/save/reopen, DNS, theme, protected transfer, team lifecycle and saved IPv6 proxy"
    )

"""Actions opened explicitly from the preferences window."""

from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .archives import atomic_write
from .manager_tools import clear_caches, event_text
from .ui_components import center_dialog, dialog_heading


def logs(app, parent):
    tr = app.tr
    win = tk.Toplevel(parent)
    win.title(tr("Журнал событий"))
    win.transient(parent)
    win.geometry("720x460")
    center_dialog(win, parent)
    body = ttk.Frame(win, padding=16)
    body.pack(fill="both", expand=True)
    dialog_heading(body, tr("Журнал событий"), "list")
    footer = ttk.Frame(body)
    footer.pack(side="bottom", fill="x", pady=(10, 0))
    text = tk.Text(body, wrap="none", font=("Consolas", 9), relief="flat")
    scroll = ttk.Scrollbar(body, command=text.yview)
    scroll.pack(side="right", fill="y")
    text.configure(yscrollcommand=scroll.set)
    text.pack(fill="both", expand=True)

    def refresh():
        text.configure(state="normal")
        text.delete("1.0", "end")
        text.insert("1.0", event_text(app.store))
        text.see("end")
        text.configure(state="disabled")

    def copy():
        win.clipboard_clear()
        win.clipboard_append(text.get("1.0", "end-1c"))

    for label, fn in [
        ("Обновить", refresh),
        ("Копировать", copy),
        ("Открыть папку", lambda: os.startfile(app.store.root)),
    ]:
        ttk.Button(footer, text=tr(label), command=lambda cb=fn: app.guard(cb)).pack(side="left", padx=(0, 5))
    refresh()
    return win


def traffic(app, parent):
    tr = app.tr
    activity = app.manager.activity
    win = tk.Toplevel(parent)
    win.title(tr("Посещённые домены"))
    win.transient(parent)
    win.geometry("820x440")
    center_dialog(win, parent)
    body = ttk.Frame(win, padding=16)
    body.pack(fill="both", expand=True)
    dialog_heading(body, tr("Посещённые домены"), "globe")
    tools = ttk.Frame(body)
    tools.pack(side="bottom", fill="x", pady=(10, 0))
    from .table_controls import managed_table

    columns = [
        ("name", "Профиль", 128),
        ("host", "Домен", 170),
        ("connections", "Соединения", 80),
        ("blocked", "Блокировки", 80),
        ("sent", "Отправлено, Б", 100),
        ("received", "Получено, Б", 100),
        ("last", "Последнее обращение", 146),
    ]
    order = [6, True]

    def sort(key):
        index = next(i for i, col in enumerate(columns) if col[0] == key)
        order[:] = [index, not order[1] if index == order[0] else False]
        refresh()

    table = managed_table(body, columns, tr, sort)

    def refresh():
        names = {r["id"]: json.loads(r["config"])["name"] for r in app.store.list() + app.store.list(True)}
        rows = [
            (
                names.get(r[0], r[0]),
                *tuple(r)[1:6],
                datetime.fromtimestamp(r[6]).strftime("%Y-%m-%d %H:%M:%S"),
            )
            for r in activity.rows()
        ]
        table.delete(*table.get_children())
        for row in sorted(rows, key=lambda r: r[order[0]], reverse=order[1]):
            table.insert("", "end", values=row)

    def clear():
        if messagebox.askyesno(win.title(), tr("Очистить журнал доменов всех профилей?"), parent=win):
            activity.clear()
            refresh()

    ttk.Button(tools, text=tr("Обновить"), command=lambda: app.guard(refresh)).pack(side="left")
    ttk.Button(tools, text=tr("Очистить журнал"), command=lambda: app.guard(clear)).pack(side="right")
    refresh()
    return win


def cleanup(app, parent):
    tr = app.tr
    if not messagebox.askyesno(
        tr("Кэш браузера"),
        tr("Очистить HTTP-кэш, кэш кода и графики у остановленных профилей?"),
        parent=parent,
    ):
        return
    removed, skipped = clear_caches(app.store, app.life)
    app.message.set(
        tr("Очищено каталогов кэша: {count}. Пропущено занятых профилей: {skipped}.").format(
            count=removed, skipped=skipped
        )
    )


def transfer(app, parent, action):
    from .portable_settings import checked, restore, seal, snapshot, unseal

    tr = app.tr
    kinds = [("Extrad", ".extradcfg")]
    password = lambda label: simpledialog.askstring(
        tr("Зашифрованный архив"), tr(label), parent=parent, show="•"
    )
    if action == "export":
        document = snapshot(app.store)
    else:
        source = filedialog.askopenfilename(parent=parent, filetypes=kinds)
        if not source:
            return
        old = password("Пароль архива")
        if old is None:
            return
        document = unseal(Path(source), old)
        profiles, templates, groups = checked(document)
        summary = tr("Профилей: {p}. Шаблонов: {t}. Групп: {g}.").format(
            p=len(profiles), t=len(templates), g=len(groups)
        )
        if action == "verify":
            messagebox.showinfo(tr("Архив проверен"), summary, parent=parent)
            return
        if action == "import":
            if messagebox.askyesno(tr("Создать копии профилей?"), summary, parent=parent):
                restore(app.store, document)
                app.refresh()
                app.message.set(tr("Настройки импортированы."))
            return
    target = filedialog.asksaveasfilename(parent=parent, filetypes=kinds, defaultextension=".extradcfg")
    if not target:
        return
    new = password("Новый пароль (минимум 12 символов)")
    if new is None:
        return
    again = password("Повторите новый пароль")
    if again is None:
        return
    if new != again:
        raise ValueError(tr("Пароли не совпадают."))
    atomic_write(Path(target), seal(document, new))
    app.message.set(tr("Зашифрованный архив сохранён."))


def api_key(app, parent, rotate=False):
    from .local_api import api_token

    tr = app.tr
    if rotate and not messagebox.askyesno(
        tr("Ключ локального API"), tr("Выпустить новый ключ и отозвать старый?"), parent=parent
    ):
        return
    token = api_token(app.store.root, rotate=rotate)
    if app.manager.api:
        app.manager.api.token = token
    from .clipboard_win import write_private_text
    sequence = write_private_text(app.root.winfo_id(),token)
    app.manager.expire_clipboard(sequence)
    app.message.set(tr("Ключ локального API скопирован."))


def ram(app, parent):
    from .windows_settings import manager_command, ram_workspace

    folder = filedialog.askdirectory(parent=parent, title=app.tr("Том RAM-диска"))
    if not folder:
        return
    destination = ram_workspace(folder)
    if destination == app.store.root:
        raise ValueError("Это рабочее пространство уже открыто.")
    subprocess.Popen(manager_command(destination, app.life.browser))


def team_server(app, parent):
    from .credentials import save_credential
    from .team_server import ManagedServer
    from .team_store import TeamStore

    tr = app.tr
    if app.manager.team:
        app.manager.team.close()
        app.manager.team = None
        app.message.set(tr("Командный сервер остановлен."))
        return
    directory = app.store.root / "local-team"
    directory.mkdir(exist_ok=True)
    if directory.resolve() != directory:
        raise ValueError(tr("Небезопасный каталог командного сервера."))
    database = directory / "team.sqlite"
    service = ManagedServer(database)
    try:
        store = TeamStore(database)
        try:
            if not store.db.execute("SELECT 1 FROM members").fetchone():
                owner = filedialog.asksaveasfilename(
                    parent=parent,
                    defaultextension=".key",
                    filetypes=[("Extrad key", "*.key")],
                    title=tr("Сохранить ключ владельца"),
                )
                if not owner:
                    return
                store.bootstrap(persist=lambda result: save_credential(Path(owner), result))
        finally:
            store.close()
        service.start()
        app.manager.team = service
    finally:
        if app.manager.team is not service:
            service.close()
    app.message.set(tr("Командный сервер запущен. В разделе «Команда» откройте файл доступа."))

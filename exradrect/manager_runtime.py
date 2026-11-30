"""Manager-level launch preferences and integrations around the existing lifecycle."""

from collections import deque
import json
import queue
import subprocess
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from .archives import atomic_write
from .local_api import LocalAPI
from .model import validate, browser_arguments
from .site_activity import SiteActivity
from .ui_components import center_dialog, dialog_heading
from .ui_sound import play


class ManagerRuntime:
    def __init__(self, app, options, *, settings_error=False):
        self.app, self.options = app, options
        self.settings_error = settings_error
        self.activity = SiteActivity(app.store, options)
        app.life.site_activity = self.activity
        self.api = None
        self.team = None
        self.waiting = deque()
        self.bulk_timer = None
        self.resume_timer = None
        self.resuming = False
        self.next_clean = 0
        self.update_busy = False
        self.last_update = ""
        self.update_queue = queue.SimpleQueue()
        self.update_timer = None
        self.clipboard_timer = None
        self.clipboard_sequence = None
        self.links_dialog = None
        self.states = {p["id"]: p["state"] for p in app.store.list()}
        self.resume_path = app.store.root / "resume-profiles.json"
        self.start_timer = app.root.after_idle(self.start)
        app.root.bind("<Destroy>", self.dispose, add="+")

    def start(self):
        self.start_timer = None
        if self.options.api_enabled:
            try:
                self.api = LocalAPI(self.app, self.options.api_port)
            except (OSError, ValueError) as exc:
                self.app.message.set(self.app.tr("Локальный API недоступен.") + " " + str(exc))
        if self.options.reopen and self.resume_path.is_file():
            self.app.guard(self.resume)
        if self.options.auto_updates:
            self.app.guard(lambda: self.check_update(automatic=True))

    def save(self, options, appearance):
        replacement = None
        if options.api_enabled and (not self.api or self.api.port != options.api_port):
            replacement = LocalAPI(self.app, options.api_port)
        try:
            if self.settings_error and self.app.appearance_path.is_file():
                import shutil, uuid

                path = self.app.appearance_path
                with (
                    path.open("rb") as old,
                    path.with_name(f"appearance.before-repair-{uuid.uuid4()}.json").open("xb") as copy,
                ):
                    shutil.copyfileobj(old, copy)
            options.save(self.app.appearance_path, appearance)
            self.settings_error = False
        except Exception:
            if replacement:
                replacement.close()
            raise
        if self.api and (replacement or not options.api_enabled):
            self.api.close()
            self.api = None
        if replacement:
            self.api = replacement
        self.options = options
        self.activity.set_options(options)
        self.next_clean = 0
        self.app.appearance = appearance
        from .appearance import apply_theme

        apply_theme(self.app.root, appearance)
        self.app._sync_summary()
        self.app._nav_active(
            "trash" if self.app.page == "profiles" and self.app.trash_mode else self.app.page
        )
        self.app.group_tabs.draw()
        self.app.row_controls.schedule()

    def before_launch(self, pid, cfg):
        tr = self.app.tr
        if self.settings_error:
            raise ValueError(tr("Проверьте и сохраните настройки менеджера перед запуском профиля."))
        if self.resuming:
            raise ValueError(tr("Подождите завершения закрытия профилей."))
        if not cfg["proxy"] and self.options.route == "require":
            raise ValueError(tr("Для запуска требуется назначенный прокси."))
        if (
            not cfg["proxy"]
            and self.options.route == "ask"
            and not messagebox.askyesno(
                tr("Маршрут профиля"),
                tr("Использовать прямое подключение для профиля «{name}»?").format(name=cfg["name"]),
                parent=self.app.root,
            )
        ):
            return False
        identity = cfg.get("environment", {}).get("identity")
        if self.options.warn_identity and identity and self.app.life.browser:
            from .platform_win import file_version

            major = file_version(self.app.life.browser).split(".")[0]
            if (
                major.isdigit()
                and int(major) != identity["browser_major"]
                and not messagebox.askyesno(
                    tr("Проверка конфигурации"),
                    tr("Версия Chromium в профиле отличается от версии выбранного ядра. Продолжить запуск?"),
                    parent=self.app.root,
                )
            ):
                return False
        if self.options.warn_extensions and self.has_proxy_extension(pid):
            if not messagebox.askyesno(
                tr("Расширение с доступом к прокси"),
                tr("В профиле установлено расширение с разрешением proxy или vpnProvider. Продолжить?"),
                parent=self.app.root,
            ):
                return False
        return True

    def has_proxy_extension(self, pid):
        base = self.app.store.path(pid) / "Default" / "Extensions"
        for file in base.glob("*/*/manifest.json"):
            if file.resolve() != file or file.stat().st_size > 2 * 1024 * 1024:
                continue
            try:
                manifest = json.loads(file.read_text(encoding="utf-8-sig"))
                if isinstance(manifest, dict) and any(
                    p in ("proxy", "vpnProvider") for p in manifest.get("permissions", ())
                ):
                    return True
            except (ValueError, TypeError):
                continue
        return False

    def pending_launches(self):
        starting = {r["id"] for r in self.app.store.list() if r["state"] == "starting"}
        return starting | set(getattr(self.app, "_geo_launches", {}))

    def enqueue(self, ids):
        if self.resuming:
            raise ValueError(self.app.tr("Подождите завершения закрытия профилей."))
        pending = self.pending_launches() | set(self.waiting)
        for pid in ids:
            if pid not in pending:
                self.waiting.append(pid)
                pending.add(pid)
        if self.bulk_timer is None:
            self.pump()

    def pump(self):
        self.bulk_timer = None
        if self.resuming or not self.waiting:
            return
        delay = 125
        try:
            pending = self.pending_launches()
            if len(pending) < self.options.parallel:
                pid = self.waiting.popleft()
                if pid not in pending:
                    self.app.guard(lambda: self.app.launch_profile(pid))
                delay = self.options.delay_ms
        finally:
            if self.waiting:
                self.bulk_timer = self.app.root.after(max(1, delay), self.pump)

    def cancel(self, pid):
        if pid in self.waiting:
            self.waiting.remove(pid)
            return True
        return False

    def resume(self):
        ids = json.loads(self.resume_path.read_text(encoding="utf-8"))
        if not isinstance(ids, list):
            raise ValueError("Повреждён список восстановления.")
        self.app.life.reconcile()
        eligible = {p["id"] for p in self.app.store.list() if p["state"] == "stopped" and p["clean"]}
        self.resume_path.unlink()
        self.enqueue([pid for pid in ids if pid in eligible])

    def request_quit(self):
        if not self.options.reopen:
            return False
        if self.resuming:
            return True
        app = self.app
        app.life.reconcile()
        active = [
            p["id"] for p in app.store.list() if p["state"] in ("starting", "running", "stopping", "saving")
        ]
        if not active:
            return False
        if not messagebox.askyesno(
            app.tr("Возобновление профилей"),
            app.tr("Закрыть работающие профили и открыть их при следующем запуске Extrad?"),
            parent=app.root,
        ):
            return True
        self.resuming = True
        self.waiting.clear()
        getattr(app, "_geo_launches", {}).clear()
        if self.bulk_timer:
            app.root.after_cancel(self.bulk_timer)
            self.bulk_timer = None
        deadline = time.monotonic() + 40

        def check():
            self.resume_timer = None
            try:
                app.life.reconcile()
                states = [app.store.get(pid) for pid in active]
                if all(p["state"] == "stopped" and p["clean"] for p in states):
                    atomic_write(self.resume_path, json.dumps(active).encode())
                    self.resuming = False
                    app.root.destroy()
                    return
                if time.monotonic() >= deadline or any(p["state"] == "recovery" for p in states):
                    self.resuming = False
                    app.message.set(
                        app.tr("Часть профилей не подтвердила закрытие. Менеджер остаётся открытым.")
                    )
                    return
                for profile in states:
                    if profile["state"] == "running":
                        app.life.stop(profile["id"])
                self.resume_timer = app.root.after(500, check)
            except Exception as error:
                self.resuming = False
                app.message.set(app.tr("Не удалось завершить сеанс.") + " " + str(error))

        check()
        return True

    def tick(self):
        states = {p["id"]: p["state"] for p in self.app.store.list()}
        if any(
            pid in self.states and state != self.states[pid] and state in ("running", "stopped")
            for pid, state in states.items()
        ):
            play(self.options, "events")
        self.states = states
        if self.app.appearance.theme == "system":
            from .windows_settings import dark_mode

            if self.app.root._ui_dark != dark_mode():
                from .appearance import apply_theme

                apply_theme(self.app.root, self.app.appearance)
                self.app.group_tabs.draw()
                self.app.row_controls.schedule()
                self.app.summary.draw()
        self.activity.flush()
        if self.options.retention_days and time.monotonic() >= self.next_clean:
            self.next_clean = time.monotonic() + 3600
            cutoff = time.time() - self.options.retention_days * 86400
            for row in self.app.store.list(True):
                if row["trashed"] <= cutoff and row["state"] in ("stopped", "recovery"):
                    self.app.service.purge(row["id"])
                    if row["id"] in self.app._undo_deleted:
                        self.app._undo_deleted.remove(row["id"])
                        self.app._sync_undo()
        if self.links_dialog is None or not self.links_dialog.winfo_exists():
            from .link_requests import receive

            url = receive(self.app.store.root)
            if url:
                self.pick_link(url)

    def pick_link(self, url):
        app = self.app
        root = app.root
        root.deiconify()
        root.lift()
        window = self.links_dialog = tk.Toplevel(root)
        window.transient(root)
        window.title(app.tr("Открыть ссылку"))
        center_dialog(window, root)
        panel = ttk.Frame(window, padding=18)
        panel.pack(fill="both", expand=True)
        from urllib.parse import urlsplit
        dialog_heading(panel, app.tr("Открыть ссылку"), "globe", urlsplit(url).netloc[:210])
        rows = [r for r in app.store.list() if r["state"] in ("running", "stopped")]
        choice = ttk.Combobox(
            panel,
            values=[json.loads(r["config"])["name"] + " · " + r["id"][:8] for r in rows],
            state="readonly",
            width=48,
        )
        choice.pack(fill="x")
        if len(rows) == 1:
            choice.current(0)
        elif not rows:
            ttk.Label(panel, text=app.tr("Сначала создайте профиль.")).pack()

        def open_link():
            index = choice.current()
            if index < 0:
                return
            self.open_link(rows[index]["id"], url)
            window.destroy()

        open_button = ttk.Button(
            panel, text=app.tr("Открыть"), state="normal" if len(rows)==1 else "disabled",
            command=lambda: app.guard(open_link),
        )
        open_button.pack(anchor="e", pady=(10, 0))
        choice.bind("<<ComboboxSelected>>", lambda _: open_button.state(["!disabled"]))
        window.bind("<Escape>", lambda _: window.destroy())

    def open_link(self, pid, url=None, *, browser_page=None):
        app = self.app
        if browser_page:
            from .browser_pages import PAGES

            url = PAGES[browser_page]
        else:
            validate({"start_pages": [url]})
        app.life.reconcile()
        record = app.store.get(pid)
        if record["trashed"] is not None:
            raise ValueError("Сначала восстановите профиль из корзины.")
        if record["state"] == "stopped":
            return (
                app.launch_profile(pid, browser_page=browser_page)
                if browser_page
                else app.launch_profile(pid, open_url=url)
            )
        if record["state"] != "running":
            raise ValueError("Профиль занят.")
        controller = app.life.controllers.get(pid)
        if controller and controller.process.poll() is None:
            return controller.open_url(url)
        child = app.life.children.get(pid)
        if child is None or child.poll() is not None:
            raise ValueError("Откройте ссылку в окне этого профиля или выберите остановленный профиль.")
        cfg = json.loads(record["config"])
        if cfg["environment"]:
            raise ValueError("Профиль занят.")
        relay = app.life.relays.get(pid)
        args = browser_arguments(app.store.path(pid), cfg, relay.endpoint if relay else None)
        subprocess.Popen(
            [child.args[0], *args[: -len(cfg["start_pages"])], url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def check_update(self, automatic=False):
        if self.update_busy:
            return
        from .manager_tools import update_info

        route = self.options.manager_proxy
        upstream = None
        if route not in ("system", "direct"):
            from .proxy_library import ProxyLibrary

            library = ProxyLibrary(self.app.store)
            if not any(str(row["id"]) == route for row in library.rows()):
                raise ValueError("Выбранный прокси менеджера недоступен.")
            upstream = library.credentials(int(route))
        self.update_busy = True

        def check():
            try:
                self.update_queue.put((update_info(route, upstream), None))
            except Exception as exc:
                self.update_queue.put((None, exc))

        threading.Thread(target=check, daemon=True, name="release-check").start()

        def done():
            try:
                result, error = self.update_queue.get_nowait()
            except queue.Empty:
                self.update_timer = self.app.root.after(125, done)
                return
            self.update_busy = False
            self.update_timer = None
            if error:
                msg = self.app.tr("Проверка выпуска не удалась.") + " " + type(error).__name__
            else:
                tag, new = result
                msg = self.app.tr("Доступен новый выпуск." if new else "Актуальная версия.") + " " + tag
            self.last_update = msg
            if not automatic or error or result[1]:
                self.app.message.set(msg)
            label = getattr(self.app, "release_status", None)
            if label is not None:
                label.set(msg)

        self.update_timer = self.app.root.after(100, done)

    def expire_clipboard(self, sequence):
        if self.clipboard_timer:
            self.app.root.after_cancel(self.clipboard_timer)
        self.clipboard_sequence = sequence
        self.clipboard_timer = self.app.root.after(60000, self.clear_clipboard)

    def clear_clipboard(self, closing=False):
        from .clipboard_win import clear_private_text

        self.clipboard_timer = None
        if self.clipboard_sequence and not clear_private_text(self.clipboard_sequence):
            if not closing:
                self.clipboard_timer = self.app.root.after(1500, self.clear_clipboard)
            return
        self.clipboard_sequence = None

    def dispose(self, event):
        if event.widget is not self.app.root:
            return
        for timer in (self.start_timer, self.update_timer, self.bulk_timer, self.resume_timer, self.clipboard_timer):
            if timer:
                self.app.root.after_cancel(timer)
        self.clear_clipboard(closing=True)
        if self.api:
            self.api.close()
        if self.team:
            self.team.close()
        self.activity.flush()

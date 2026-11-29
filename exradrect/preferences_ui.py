"""Searchable preferences shared by the source and portable Windows manager."""

from dataclasses import fields
import json
import os
from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk
import webbrowser

from .appearance import Appearance, palette
from .manager_settings import ManagerSettings
from .manager_tools import RELEASES
from .model import proxy_uri
from .proxy_library import ProxyLibrary
from .ui_components import SearchBox, center_dialog, dialog_heading
from . import settings_actions as actions
from . import windows_settings as windows


class Preferences:
    def __init__(self, app):
        self.app, self.tr = app, app.tr
        self.win = w = tk.Toplevel(app.root)
        w.transient(app.root)
        w.title(self.tr("Настройки Extrad"))
        maxw, maxh = app.root.maxsize()
        w.geometry(f"{min(835, maxw)}x{min(635, maxh)}")
        w.minsize(min(620, maxw), min(460, maxh))
        center_dialog(w, app.root)
        self.sections = []
        self.pages = {}
        self.vars = {}
        body = ttk.Frame(w, padding=(18, 14))
        body.pack(fill="both", expand=True)
        dialog_heading(body, self.tr("Настройки"), "settings")
        self.query = tk.StringVar(w)
        self.search = SearchBox(body, self.query, self.tr("Найти настройку…"), width=32)
        self.search.pack(fill="x", pady=(0, 10))
        footer = ttk.Frame(body)
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Button(
            footer, text=self.tr("Сохранить"), style="Accent.TButton", command=lambda: app.guard(self.save)
        ).pack(side="right")
        ttk.Button(footer, text=self.tr("Отмена"), command=w.destroy).pack(side="right", padx=(0, 8))
        self.tabs = ttk.Notebook(body, style="Settings.TNotebook")
        self.tabs.pack(fill="both", expand=True)
        self.empty = ttk.Label(body, text=self.tr("Нет совпадений"), style="Muted.TLabel")
        self.look = self.page("Оформление")
        self.core = self.page("Chromium")
        self.profiles = self.page("Профили")
        self.audio = self.page("Звук")
        self.system = self.page("Система")
        self.launch = self.page("Запуск")
        self.network = self.page("Сеть")
        self.privacy = self.page("Приватность")
        self.integrations = self.page("Интеграции")
        self.advanced = self.page("Обслуживание")
        self.options = app.manager.options
        for field in fields(self.options):
            value = getattr(self.options, field.name)
            if field.name == "block_domains":
                continue
            cls = tk.BooleanVar if type(value) is bool else tk.StringVar
            self.vars[field.name] = cls(w, value=value)
        self.appearance_settings()
        self.profile_settings()
        self.system_settings()
        self.launch_settings()
        self.network_settings()
        self.privacy_settings()
        self.integration_settings()
        self.advanced_settings()
        self.query.trace_add("write", self.filter)
        w.bind("<Escape>", lambda _: w.destroy())
        w.bind("<Control-KeyPress>", self.focus_search)
        w.bind("<MouseWheel>", self.wheel, add="+")
        w.after_idle(self.search.entry.focus_set)
        w.editor = self

    def page(self, title):
        outer = ttk.Frame(self.tabs)
        self.tabs.add(outer, text=self.tr(title))
        canvas = tk.Canvas(outer, bg=palette(outer).surface, highlightthickness=0)
        bar = ttk.Scrollbar(outer, command=canvas.yview)
        bar.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True)
        canvas.configure(yscrollcommand=bar.set)
        content = ttk.Frame(canvas, padding=(14, 7))
        handle = canvas.create_window(0, 0, anchor="nw", window=content)
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(handle, width=e.width))
        content.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        self.pages[content] = (outer, canvas)
        return content

    def wheel(self, event):
        if event.widget.winfo_class() in ("Text", "TCombobox", "TSpinbox"):
            return
        for outer, canvas in self.pages.values():
            if str(outer) == self.tabs.select() and canvas.yview() != (0.0, 1.0):
                canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
                return "break"

    def focus_search(self, event):
        if event.keycode == 0x46 or event.keysym.lower() == "f":
            self.search.entry.focus_set()
            return "break"

    def section(self, page, title, *keywords):
        section = ttk.Frame(page)
        section.pack(fill="x", pady=(0, 12))
        ttk.Label(section, text=self.tr(title), style="Section.TLabel").pack(anchor="w", pady=(3, 4))
        self.sections.append((page, section, [self.tr(k).casefold() for k in (title, *keywords)]))
        return section

    def add_words(self, section, *labels):
        self.sections[-1][2].extend(self.tr(label).casefold() for label in labels)

    def note(self, section, text):
        ttk.Label(section, text=self.tr(text), style="Muted.TLabel", wraplength=430, justify="left").pack(
            anchor="w", pady=(3, 5)
        )

    def toggle(self, section, key, text):
        self.add_words(section, text)
        ttk.Checkbutton(section, text=self.tr(text), variable=self.vars[key]).pack(anchor="w", pady=2)

    def button(self, section, text, action):
        self.add_words(section, text)
        ttk.Button(section, text=self.tr(text), command=lambda: self.app.guard(action)).pack(
            anchor="w", pady=2
        )

    def choices(self, section, var, options, *, column=False):
        row = ttk.Frame(section)
        row.pack(anchor="w")
        for value, label in options:
            self.add_words(section, label)
            ttk.Radiobutton(row, text=self.tr(label), value=value, variable=var).pack(
                side="top" if column else "left", anchor="w", padx=(0, 8), pady=2
            )

    def numeric(self, section, key, low, high, increment=1):
        ttk.Spinbox(
            section, textvariable=self.vars[key], from_=low, to=high, increment=increment, width=10
        ).pack(anchor="w")

    def appearance_settings(self):
        a = self.app.appearance
        w = self.win
        self.theme = tk.StringVar(w, a.theme)
        self.accent = tk.StringVar(w, a.accent)
        self.language = tk.StringVar(w, a.language)
        self.zoom = tk.StringVar(w, str(a.zoom))
        self.compact = tk.BooleanVar(w, a.compact)
        self.summary = tk.BooleanVar(w, a.summary)
        s = self.section(self.look, "Тема интерфейса")
        self.choices(s, self.theme, [("light", "Светлая"), ("dark", "Тёмная"), ("system", "Как в Windows")])
        s = self.section(self.look, "Акцент")
        self.choices(
            s, self.accent, [("mono", "Графит"), ("iris", "Ирис"), ("ocean", "Океан"), ("berry", "Ягода")]
        )
        self.custom = ttk.Button(s, command=self.custom_color)
        self.custom.pack(anchor="w", pady=(5, 0))
        self.accent.trace_add("write", self.custom_label)
        self.custom_label()
        s = self.section(self.look, "Масштаб интерфейса")
        self.choices(s, self.zoom, [(str(i), str(i) + "%") for i in (80, 90, 100, 110, 125, 150)])
        s = self.section(self.look, "Язык интерфейса (после перезапуска)")
        self.choices(s, self.language, [("ru", "Русский"), ("en", "English"), ("system", "Как в Windows")])
        s = self.section(
            self.look, "Рабочая область", "Компактные строки таблиц", "Сводка под таблицей профилей"
        )
        for var, label in [
            (self.compact, "Компактные строки таблиц"),
            (self.summary, "Сводка под таблицей профилей"),
        ]:
            ttk.Checkbutton(s, text=self.tr(label), variable=var).pack(anchor="w")
        self.toggle(s, "motion", "Анимация уведомлений")
        s = self.section(self.core, "Ядро Chromium")
        self.core_path = ttk.Label(
            s, text=self.app.life.browser or self.tr("Ядро не выбрано"), style="Muted.TLabel", wraplength=420
        )
        self.core_path.pack(anchor="w")
        self.button(s, "Выбрать файл ядра…", self.pick_core)
        self.note(s, "Выбранный файл сразу применяется к следующим запускам.")
        self.button(s, "Диагностика", self.app.diagnostics)
        s = self.section(self.audio, "Звуки интерфейса")
        self.toggle(s, "sounds", "Включить звуки")
        self.choices(
            s, self.vars["sound_pack"], [("soft", "Мягкий"), ("glass", "Стекло"), ("pulse", "Импульс")]
        )
        s = self.section(self.audio, "Громкость, %")
        self.numeric(s, "volume", 0, 100, 5)
        from dataclasses import replace

        def preview():
            from .ui_sound import play

            play(
                replace(
                    self.options,
                    sound_pack=self.vars["sound_pack"].get(),
                    volume=int(self.vars["volume"].get()),
                ),
                "feedback",
                preview=True,
            )

        self.button(s, "Прослушать", preview)
        s = self.section(self.audio, "События")
        for key, label in [
            ("sound_interface", "Навигация"),
            ("sound_feedback", "Сообщения и ошибки"),
            ("sound_events", "Запуск и остановка профилей"),
        ]:
            self.toggle(s, key, label)

    def custom_label(self, *_):
        value = self.accent.get()
        self.custom.configure(
            text=self.tr("Свой цвет…") + ((" " + value.upper()) if value.startswith("#") else "")
        )

    def custom_color(self):
        color = colorchooser.askcolor(
            parent=self.win,
            initialcolor=self.accent.get() if self.accent.get().startswith("#") else palette(self.win).accent,
        )[1]
        if color:
            self.accent.set(color)

    def pick_core(self):
        self.app.settings()
        self.core_path.configure(text=self.app.life.browser or self.tr("Ядро не выбрано"))

    def system_settings(self):
        s = self.section(self.system, "Работа в Windows", "Автозапуск")
        self.login = tk.BooleanVar(self.win, windows.autostart(self.app.store.root))
        ttk.Checkbutton(s, text=self.tr("Запускать Extrad при входе в Windows"), variable=self.login).pack(
            anchor="w"
        )
        self.toggle(s, "reopen", "Возобновлять профили после штатного выхода")
        self.toggle(s, "notices", "Показывать уведомления в менеджере")
        self.toggle(s, "desktop_notices", "Показывать уведомления Windows при свёрнутом окне")
        s = self.section(self.system, "Браузер по умолчанию", "HTTP", "HTTPS")
        associations = tk.StringVar(self.win)

        def update_associations(event=None):
            if event is not None and event.widget is not self.win:
                return
            schemes = windows.default_link_schemes(self.app.store.root)
            associations.set(
                self.tr("Extrad открывает") + " " + ", ".join(schemes)
                if schemes
                else self.tr("Выбранный в Windows браузер обрабатывает ссылки.")
            )

        ttk.Label(s, textvariable=associations).pack(anchor="w")
        update_associations()
        self.win.bind("<FocusIn>", update_associations, add="+")
        self.note(
            s,
            "Зарегистрируйте Extrad и выберите его в Windows. При открытии ссылки менеджер предложит профиль.",
        )
        self.button(
            s,
            "Зарегистрировать Extrad для ссылок…",
            lambda: windows.register_links(self.app.store.root, self.app.life.browser),
        )
        self.button(s, "Приложения по умолчанию", lambda: windows.open_os_page("defaultapps"))
        s = self.section(self.system, "Разрешения Windows")
        self.button(s, "Микрофон", lambda: windows.open_os_page("privacy-microphone"))
        self.button(s, "Камера", lambda: windows.open_os_page("privacy-webcam"))
        self.button(s, "Системные уведомления", lambda: windows.open_os_page("notifications"))

    def profile_settings(self):
        from .browser_pages import PAGES

        s = self.section(self.profiles, "Управление профилем")
        rows = self.app.store.list()
        values = [json.loads(row["config"])["name"] + " · " + row["id"][:8] for row in rows]
        profiles = ttk.Combobox(s, state="readonly", values=values, width=36)
        profiles.pack(anchor="w")
        if rows:
            selection = self.app.table.selection()
            profiles.current(next((i for i, r in enumerate(rows) if r["id"] in selection), 0))

        def selected():
            return rows[profiles.current()]["id"]

        s = self.section(self.profiles, "Страницы браузера", *PAGES)
        self.note(s, "Страница откроется в выбранном профиле с его маршрутом и настройками.")
        labels = list(PAGES)
        pages = ttk.Combobox(s, state="readonly", values=[self.tr(label) for label in labels], width=36)
        pages.current(0)
        pages.pack(anchor="w")
        ttk.Button(
            s,
            text=self.tr("Открыть"),
            state="normal" if rows else "disabled",
            command=lambda: self.app.guard(
                lambda: self.app.manager.open_link(selected(), browser_page=labels[pages.current()])
            ),
        ).pack(anchor="w", pady=3)
        s = self.section(self.profiles, "Настройки профиля")
        for label, action in [
            ("Изменить профиль", lambda: self.app.editor(selected())),
            ("Назначить прокси", lambda: self.app.assign_proxy(selected())),
        ]:
            ttk.Button(
                s,
                text=self.tr(label),
                state="normal" if rows else "disabled",
                command=lambda fn=action: self.app.guard(fn),
            ).pack(anchor="w", pady=2)
        self.button(s, "Создать профиль", self.app.editor)
        self.button(s, "Создание из шаблона", self.app.template_window)

    def launch_settings(self):
        s = self.section(self.launch, "Пауза между запусками, мс")
        self.numeric(s, "delay_ms", 0, 60000, 100)
        s = self.section(self.launch, "Одновременные запуски")
        self.numeric(s, "parallel", 1, 20)
        self.note(
            s, "Действует на очередь массового запуска. Уже работающие профили не занимают место в очереди."
        )
        s = self.section(self.launch, "Маршрут профиля")
        self.choices(
            s,
            self.vars["route"],
            [
                ("allow", "Разрешить прямое соединение"),
                ("ask", "Спрашивать перед прямым соединением"),
                ("require", "Требовать назначенный прокси"),
            ],
            column=True,
        )
        s = self.section(self.launch, "Проверки перед запуском")
        self.toggle(s, "warn_identity", "Предупреждать о расхождении версий Chromium")
        self.toggle(s, "warn_extensions", "Предупреждать об установленных расширениях с доступом к прокси")

    def network_settings(self):
        s = self.section(self.network, "Прокси запросов менеджера")
        entries = [("system", self.tr("Системный маршрут")), ("direct", self.tr("Прямое соединение"))]
        for r in ProxyLibrary(self.app.store).rows():
            entries.append((str(r["id"]), f"{r['id']} · {proxy_uri(r['endpoint'])}"))
        current = self.options.manager_proxy
        if current not in dict(entries):
            entries.append((current, self.tr("Сохранённый прокси недоступен") + " · " + current))
        self.manager_routes = [k for k, v in entries]
        self.route_combo = ttk.Combobox(s, state="readonly", values=[v for k, v in entries], width=40)
        self.route_combo.current(self.manager_routes.index(current))
        self.route_combo.pack(anchor="w")
        self.note(
            s,
            "Этим маршрутом проверяются обновления Extrad. Профили и проверка прокси используют свой маршрут.",
        )
        self.button(s, "Прокси Windows", lambda: windows.open_os_page("network-proxy"))
        self.button(s, "VPN Windows", lambda: windows.open_os_page("network-vpn"))
        s = self.section(self.network, "DNS-сервер по умолчанию", "HTTPS", "TLS", "TCP")
        ttk.Combobox(
            s,
            textvariable=self.vars["default_dns"],
            values=("", "https://dns.google/dns-query", "https://cloudflare-dns.com/dns-query"),
            width=44,
        ).pack(anchor="w")
        self.note(
            s,
            "Оставьте пустым для обычного DNS. В редакторе профиля можно выбрать другой сервер. Изменения применяются при следующем запуске профиля.",
        )
        s = self.section(self.network, "Блокировка доменов", "DNS")
        self.note(
            s,
            "По одному имени или IP на строку. Правила включают поддомены и действуют на TCP-соединения браузера после запуска профиля.",
        )
        self.domains = tk.Text(s, height=5, width=36, wrap="none", relief="solid", borderwidth=1)
        self.domains.pack(fill="x")
        self.domains.insert("1.0", "\n".join(self.options.block_domains))
        self.button(s, "Добавить из TXT…", self.import_domains)

    def import_domains(self):
        file = filedialog.askopenfilename(
            parent=self.win, filetypes=[("TXT / hosts", "*.txt"), (self.tr("Все файлы"), "*")]
        )
        if not file:
            return
        path = Path(file)
        if path.stat().st_size > 1024 * 1024:
            raise ValueError("Список доменов больше 1 МиБ.")
        names = []
        from .manager_settings import domain_list

        for line in path.read_text(encoding="utf-8-sig").splitlines():
            parts = line.partition("#")[0].split()
            if not parts:
                continue
            if parts[0] in ("0.0.0.0", "127.0.0.1", "::1") and len(parts) > 1:
                parts = parts[1:]
            names.extend(parts)
        checked = domain_list(names)
        if checked:
            self.domains.insert("end", "\n" + "\n".join(checked))

    def privacy_settings(self):
        s = self.section(self.privacy, "История доменов")
        self.toggle(s, "record_sites", "Сохранять домены и объём TCP-трафика")
        self.note(
            s,
            "Сохраняются домен, профиль, время и счётчики. Содержимое запросов и полные URL не записываются.",
        )
        self.button(s, "Посещённые домены", lambda: actions.traffic(self.app, self.win))
        s = self.section(self.privacy, "Срок хранения в корзине")
        self.choices(
            s,
            self.vars["retention_days"],
            [(str(i), "Бессрочно" if i == 0 else str(i)) for i in (0, 1, 7, 14, 30, 90)],
        )
        self.note(s, "Значения указаны в днях. По истечении срока содержимое профиля удаляется окончательно.")
        s = self.section(self.privacy, "Зашифрованный архив", "Пароль", "Импорт", "Экспорт")
        self.note(
            s,
            "Перенос между ПК включает настройки профилей, группы и шаблоны. Для копии данных сайтов на этом ПК используйте резервную копию профиля.",
        )
        for key, label in [
            ("export", "Экспорт с паролем…"),
            ("import", "Восстановить настройки…"),
            ("verify", "Проверить пароль архива…"),
            ("rekey", "Сменить пароль архива…"),
        ]:
            self.button(s, label, lambda value=key: actions.transfer(self.app, self.win, value))

    def integration_settings(self):
        s = self.section(self.integrations, "Локальный API", "HTTP", "Bearer")
        self.toggle(s, "api_enabled", "Включить API на 127.0.0.1")
        self.note(s, "Порт HTTP API")
        self.numeric(s, "api_port", 1, 65535)
        self.note(s, "GET /v1/status · GET /v1/groups · GET /v1/profiles · POST /v1/profiles")
        self.button(s, "Скопировать ключ API", lambda: actions.api_key(self.app, self.win))
        self.button(s, "Перевыпустить ключ", lambda: actions.api_key(self.app, self.win, True))
        s = self.section(self.integrations, "Командные конфигурации")
        self.note(
            s,
            "Сервер этой команды работает на вашем ПК. Участники, версии и восстановление доступны в разделе «Команда».",
        )

        def team_label():
            return self.tr(
                "Остановить локальный сервер" if self.app.manager.team else "Запустить локальный сервер"
            )

        def toggle_team():
            actions.team_server(self.app, self.win)
            team.configure(text=team_label())

        self.add_words(s, "Запустить локальный сервер", "Остановить локальный сервер")
        team = ttk.Button(s, text=team_label(), command=lambda: self.app.guard(toggle_team))
        team.pack(anchor="w", pady=2)
        self.button(s, "Открыть команду", self.app.team_window)

    def advanced_settings(self):
        s = self.section(self.advanced, "Обновления Extrad", "GitHub")
        self.toggle(s, "auto_updates", "Проверять новые выпуски при запуске")
        from . import __version__

        self.app.release_status = tk.StringVar(
            self.win, self.app.manager.last_update or "Extrad " + __version__
        )
        ttk.Label(s, textvariable=self.app.release_status, style="Muted.TLabel").pack(anchor="w")
        self.button(s, "Проверить обновления", self.app.manager.check_update)
        self.button(s, "Открыть выпуски", lambda: webbrowser.open(RELEASES))
        s = self.section(self.advanced, "Локальные данные")
        self.button(s, "Открыть папку данных", lambda: os.startfile(self.app.store.root))
        self.button(s, "Очистить кэш браузера…", lambda: actions.cleanup(self.app, self.win))
        self.button(s, "Журнал событий", lambda: actions.logs(self.app, self.win))
        self.button(s, "Диагностика", self.app.diagnostics)
        s = self.section(self.advanced, "Рабочее пространство в RAM")
        self.note(
            s,
            "Откройте отдельное хранилище на смонтированном RAM-диске Windows. После отключения тома его данные исчезнут.",
        )
        self.button(s, "Выбрать RAM-диск…", lambda: actions.ram(self.app, self.win))

    def filter(self, *_):
        term = self.query.get().strip().casefold()
        visible = set()
        for page, section, words in self.sections:
            section.pack_forget()
            outer, canvas = self.pages[page]
            if term in str(self.tabs.tab(outer, "text")).casefold() or any(term in word for word in words):
                section.pack(fill="x", pady=(0, 12))
                visible.add(str(outer))
        for outer, canvas in self.pages.values():
            self.tabs.tab(outer, state="normal" if str(outer) in visible else "disabled")
            canvas.yview_moveto(0)
        if visible:
            self.empty.place_forget()
            if self.tabs.select() not in visible:
                self.tabs.select(next(tab for tab in self.tabs.tabs() if tab in visible))
        else:
            self.empty.place(in_=self.tabs, relx=0.55, rely=0.48, anchor="center")

    def save(self):
        raw = {}
        for field in fields(self.options):
            if field.name == "block_domains":
                raw[field.name] = [
                    v.strip() for v in self.domains.get("1.0", "end").splitlines() if v.strip()
                ]
            else:
                value = self.vars[field.name].get()
                raw[field.name] = int(value) if field.type is int else value
        raw["manager_proxy"] = self.manager_routes[self.route_combo.current()]
        new = ManagerSettings(**raw)
        if new.retention_days and (
            not self.options.retention_days or new.retention_days < self.options.retention_days
        ):
            if not messagebox.askyesno(
                self.tr("Срок хранения в корзине"),
                self.tr(
                    "Применить срок к корзине, включая уже удалённые профили? Просроченные данные будут удалены окончательно."
                ),
                default=messagebox.NO,
                parent=self.win,
            ):
                return
        look = Appearance(
            self.theme.get(),
            self.compact.get(),
            self.summary.get(),
            self.accent.get(),
            self.language.get(),
            int(self.zoom.get()),
        )
        root = self.app.store.root
        previous = windows.autostart(root)
        if self.login.get() != previous:
            windows.set_autostart(root, self.app.life.browser, self.login.get())
        try:
            self.app.manager.save(new, look)
        except Exception:
            if self.login.get() != previous:
                windows.set_autostart(root, self.app.life.browser, previous)
            raise
        self.win.destroy()
        self.app.message.set(self.tr("Настройки сохранены."))


def open_preferences(app):
    window = getattr(app, "preferences", None)
    if window and window.winfo_exists():
        window.lift()
        window.focus_set()
        return window
    app.preferences = Preferences(app).win
    return app.preferences

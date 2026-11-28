"""Standalone proxy checker using the same transport as Extrad."""
from dataclasses import dataclass
from pathlib import Path
import queue
from statistics import median
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from .appearance import Appearance, apply_theme, palette
from .entry_edit import install_entry_editing, paste_entry
from .model import proxy_uri
from .proxy_auto import detect_proxy
from .proxy_check import ProxyInput, check_proxy
from .proxy_files import preview_proxy_file
from .proxy_library import preview_proxy_text
from .proxy_ui import report_text
from .table_controls import managed_table


ATTEMPTS = 3
STOP_ERRORS = {
    'dns_failed', 'invalid_proxy', 'unsupported_scheme',
    'proxy_auth_required_or_rejected', 'socks_credentials_rejected',
    'socks_auth_method_rejected', 'socks4_request_rejected',
    'proxy_tls_certificate_rejected', 'tls_certificate_rejected',
}


@dataclass
class Measurement:
    proxy: ProxyInput
    attempts: tuple = ()
    error: str = ''

    @property
    def successful(self):
        return [result for result in self.attempts if result['ok']]

    @property
    def latency_ms(self):
        samples = [result['elapsed_ms'] for result in self.successful]
        return round(median(samples)) if samples else None

    @property
    def state(self):
        if not self.successful:
            return 'С ошибкой'
        if len(self.successful) < len(self.attempts):
            return 'Нестабильно'
        return 'Работает'


def measure_proxy(proxy, explicit_scheme):
    if not explicit_scheme:
        try:
            proxy = detect_proxy(proxy)
        except ValueError as error:
            return Measurement(proxy, error=str(error))
    results = []
    for _ in range(ATTEMPTS):
        result = check_proxy(proxy, timeout=5)
        results.append(result)
        if result.get('error_code') in STOP_ERRORS and not any(item['ok'] for item in results):
            break
    return Measurement(proxy, tuple(results))


class QuickCheck:
    def __init__(self, root):
        self.root = root
        self.rows = {}
        self.completed = queue.Queue()
        self.remaining = 0
        apply_theme(root, Appearance(compact=True))
        root.title('Extrad · Проверка прокси')
        root.geometry('1010x640')
        root.minsize(760, 480)
        body = ttk.Frame(root, padding=20)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='Проверка прокси', style='PageTitle.TLabel').pack(anchor='w')
        ttk.Label(body, text='Вставьте адрес с портом или откройте список TXT / CSV.',
                  foreground=palette(root).muted).pack(anchor='w', pady=(5, 12))
        bar = ttk.Frame(body)
        bar.pack(fill='x')
        self.raw = ttk.Entry(bar, show='•')
        self.raw.pack(side='left', fill='x', expand=True)
        install_entry_editing(self.raw, on_paste=self.start_text)
        self.raw.bind('<Return>', lambda _: self.start_text())
        self.controls = []
        for label, action in (
                ('Вставить', lambda: paste_entry(self.raw, self.start_text)),
                ('Проверить', self.start_text), ('Открыть файл…', self.open_file)):
            button = ttk.Button(bar, text=label, command=action)
            button.pack(side='left', padx=(8, 0))
            self.controls.append(button)
        self.message = tk.StringVar(root, 'Пример: 192.0.2.4:3128 или socks5://user:password@[2001:db8::1]:1080')
        ttk.Label(body, textvariable=self.message, wraplength=700).pack(anchor='w', pady=(12, 5))
        self.progress = ttk.Progressbar(body, mode='determinate')
        self.progress.pack(fill='x', pady=(0, 10))
        area = ttk.Frame(body)
        area.pack(fill='both', expand=True)
        columns = [('line','Строка',64), ('type','Протокол',87), ('server','Адрес прокси',170),
                   ('state','Статус',112), ('checks','Ответы',75), ('latency','Медиана',95),
                   ('ip','Выходной IP',160)]
        self.table = managed_table(area, columns, str, lambda _: None, selectmode='browse', fixed=('line',))
        for column, _, _ in columns:
            self.table.heading(column, command='')
        colors = palette(root)
        self.table.tag_configure('pending', foreground=colors.warning)
        self.table.tag_configure('works', foreground=colors.success)
        self.table.tag_configure('error', foreground=colors.danger)
        detail_box = ttk.LabelFrame(body, text='Подробности', padding=8)
        detail_box.pack(fill='both', expand=True, pady=(10, 0))
        self.details = tk.Text(detail_box, wrap='word', height=8, relief='flat', state='disabled')
        scroll = ttk.Scrollbar(detail_box, command=self.details.yview)
        scroll.pack(side='right', fill='y')
        self.details.configure(yscrollcommand=scroll.set)
        self.details.pack(fill='both', expand=True)
        self.table.bind('<<TreeviewSelect>>', self.show_details)
        self.raw.focus_set()

    def open_file(self):
        path = filedialog.askopenfilename(parent=self.root,
            filetypes=[('Списки прокси', '*.txt *.csv *.tsv'), ('Все файлы', '*.*')])
        if path:
            self.start_file(path)

    def start_file(self, path):
        try:
            rows = preview_proxy_file(path, 'http')
        except ValueError as error:
            self.message.set(str(error))
            return
        except OSError:
            self.message.set('Не удалось открыть файл. Проверьте, что он существует и доступен для чтения.')
            return
        if not rows:
            self.message.set('В файле нет строк с прокси.')
            return
        self.start(rows)

    def start_text(self):
        text = self.raw.get().strip()
        if not text:
            self.message.set('Вставьте строку прокси.')
            return
        path = Path(text.strip('"'))
        if path.is_absolute() and path.suffix.lower() in ('.txt','.csv','.tsv'):
            self.raw.delete(0, 'end')
            self.start_file(path)
            return
        try:
            rows = preview_proxy_text(text, 'http')
            if len(rows) == 1 and rows[0].item is None and not rows[0].explicit_scheme:
                socks4 = preview_proxy_text(text, 'socks4')
                if socks4[0].item is not None:
                    rows = socks4
        except ValueError as error:
            self.message.set(str(error))
            return
        if any(row.item is not None for row in rows):
            self.raw.delete(0, 'end')
        self.start(rows)

    def start(self, rows):
        if self.remaining:
            return
        self.table.delete(*self.table.get_children())
        self.rows.clear()
        self.set_details('')
        jobs = queue.Queue()
        for row in rows:
            key = str(row.number)
            if row.item is None:
                self.table.insert('', 'end', iid=key, values=(row.number,'—','—','Формат','—','—','—'),
                                  tags=('error',))
                self.rows[key] = row.error
            else:
                proxy = row.item[0]
                scheme = proxy.scheme.upper() if row.explicit_scheme else 'Авто'
                address = proxy_uri(proxy.public()).partition('://')[2]
                self.table.insert('', 'end', iid=key, values=(row.number,scheme,address,'Проверяется…','—','—','—'),
                                  tags=('pending',))
                jobs.put((key,proxy,row.explicit_scheme))
        self.remaining = jobs.qsize()
        self.progress.configure(maximum=max(self.remaining, 1), value=0)
        if rows:
            first = str(rows[0].number)
            self.table.selection_set(first)
            self.table.focus(first)
        if not self.remaining:
            self.message.set('Исправьте строки с ошибками. Причина указана в подробностях.')
            return
        for control in [self.raw, *self.controls]:
            control.state(['disabled'])
        self.message.set(f'Проверяем {self.remaining} из {len(rows)} строк…')

        def work():
            while True:
                try:
                    key, proxy, explicit = jobs.get_nowait()
                except queue.Empty:
                    return
                try:
                    result = measure_proxy(proxy, explicit)
                except Exception:
                    result = Measurement(proxy, error='Проверка прервалась из-за внутренней ошибки.')
                self.completed.put((key, result))

        for _ in range(min(self.remaining, 4)):
            threading.Thread(target=work, daemon=True, name='quick-proxy-check').start()
        self.root.after(100, self.collect)

    def collect(self):
        while True:
            try:
                key, measurement = self.completed.get_nowait()
            except queue.Empty:
                break
            self.rows[key] = measurement
            self.remaining -= 1
            successes = measurement.successful
            proxy = measurement.proxy
            scheme = proxy.scheme.upper() if measurement.attempts else '—'
            latency_ms = measurement.latency_ms
            latency = f'{latency_ms} мс' if latency_ms is not None else '—'
            checks = f'{len(successes)}/{len(measurement.attempts)}' if measurement.attempts else '—'
            address = proxy_uri(proxy.public()).partition('://')[2]
            state = measurement.state
            tag = {'Работает':'works','Нестабильно':'pending','С ошибкой':'error'}[state]
            self.table.item(key, values=(key,scheme,address,state,checks,latency,
                                         successes[-1]['external_ip'] if successes else '—'), tags=(tag,))
        self.progress.configure(value=self.progress['maximum']-self.remaining)
        self.show_details()
        if self.remaining:
            self.root.after(100, self.collect)
        else:
            for control in [self.raw, *self.controls]:
                control.state(['!disabled'])
            self.raw.focus_set()
            working = sum(isinstance(row, Measurement) and bool(row.successful) for row in self.rows.values())
            self.message.set(f'Успешная проверка у {working} из {len(self.rows)} строк. '
                             'Выберите строку, чтобы увидеть подробности.')

    def show_details(self, _=None):
        selected = self.table.selection()
        result = self.rows.get(selected[0]) if selected else None
        if isinstance(result, Measurement):
            if result.error:
                text = result.error
            else:
                sections = [f'Попытка {index}\n{report_text(attempt)}'
                            for index, attempt in enumerate(result.attempts, 1)]
                text = '\n\n'.join(sections)
        else:
            text = result or ''
        self.set_details(text)

    def set_details(self, text):
        if self.details.get('1.0', 'end-1c') != text:
            self.details.configure(state='normal')
            self.details.delete('1.0', 'end')
            self.details.insert('1.0', text)
            self.details.configure(state='disabled')


def main():
    root = tk.Tk()
    app = QuickCheck(root)
    if len(sys.argv) == 2:
        root.after_idle(app.start_file, Path(sys.argv[1]))
    root.mainloop()


if __name__ == '__main__':
    main()

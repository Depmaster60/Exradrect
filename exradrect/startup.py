"""Recoverable manager settings loading, independent of Tk."""
import json
from pathlib import Path
from .platform_win import discover_browser

LEGACY_BUILD_ROOT=Path(r'D:\ExradrectBuild')
BUILD_ROOT=Path(__file__).resolve().parents[2]/'ExradrectBuild'


def browser_setting(settings, override=''):
    if override:
        return str(Path(override).resolve()), None
    settings = Path(settings)
    if not settings.exists():
        return discover_browser(), None
    try:
        if settings.stat().st_size > 65536:
            raise ValueError('Settings too large')
        payload = json.loads(settings.read_text(encoding='utf-8-sig'))
        if not isinstance(payload, dict) or not isinstance(payload.get('browser'), str):
            raise ValueError('Invalid settings')
        browser = payload['browser']
        if not browser:
            return discover_browser(), None
        selected=Path(browser).resolve()
        if selected.is_file():return str(selected), None
        if selected.is_relative_to(LEGACY_BUILD_ROOT):
            relocated=BUILD_ROOT/selected.relative_to(LEGACY_BUILD_ROOT)
            if relocated.is_file():
                return str(relocated.resolve()), 'Используется ядро из перенесённой папки ExradrectBuild. Сохраните новый путь в настройках браузера.'
        return str(selected), 'Сохранённый файл браузера не найден. Выберите chrome.exe в настройках ядра.'
    except (OSError, ValueError):
        return discover_browser(), 'Не удалось прочитать настройки браузера. Файл сохранён без изменений; выберите браузер в настройках.'

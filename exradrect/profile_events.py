"""Permitted local lifecycle events and their history labels."""

from .model import valid_id


HISTORY_EVENTS = {
    "purged": ("Удалён окончательно", "Профиль"),
    "created": ("Профиль создан", "Профиль"),
    "configuration_updated": ("Настройки изменены", "Настройки"),
    "configuration_restored": ("Предыдущие настройки восстановлены", "Настройки"),
    "launch_requested": ("Запрошен запуск", "Запуски"),
    "close_requested": ("Запрошено закрытие", "Запуски"),
    "backup_verified": ("Копия проверена", "Копии"),
    "backup_restored": ("Копия восстановлена", "Копии"),
    "trashed": ("Перемещён в корзину", "Профиль"),
    "untrashed": ("Восстановлен из корзины", "Профиль"),
    "recovery_acknowledged": ("Восстановление подтверждено", "Профиль"),
}


def allowed_event(action, pid):
    if not isinstance(action, str) or action not in HISTORY_EVENTS:
        return False
    try:
        valid_id(pid)
    except ValueError:
        return False
    return True

"""Validated local preferences, stored with the existing appearance document."""

from dataclasses import asdict, dataclass, fields
import ipaddress
import json
import re

from .archives import atomic_write


def domain_name(value):
    name = value.strip().rstrip(".").lower()
    try:
        address = ipaddress.ip_address(name)
    except ValueError:
        pass
    else:
        scope = getattr(address, "scope_id", None)
        if scope and not re.fullmatch(r"[a-z0-9_.-]{1,64}", scope):
            raise ValueError("Укажите домен или IP без схемы, пути и порта.")
        # The zone identifies a local interface. The routing layer retains
        # the actual address; rules and history only need the IP itself.
        return str(ipaddress.ip_address(address.packed))
    try:
        name = name.encode("idna").decode("ascii")
    except UnicodeError:
        raise ValueError("Некорректное доменное имя.") from None
    if len(name) > 253 or any(
        not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in name.split(".")
    ):
        raise ValueError("Укажите домен или IP без схемы, пути и порта.")
    return name


def domain_list(value):
    if (
        not isinstance(value, (tuple, list))
        or len(value) > 10000
        or any(not isinstance(v, str) for v in value)
    ):
        raise ValueError("Некорректный список доменов.")
    return tuple(dict.fromkeys(domain_name(v) for v in value if v.strip()))


@dataclass(frozen=True)
class ManagerSettings:
    notices: bool = True
    desktop_notices: bool = False
    motion: bool = True
    sounds: bool = False
    sound_pack: str = "soft"
    volume: int = 40
    sound_interface: bool = True
    sound_feedback: bool = True
    sound_events: bool = True
    reopen: bool = False
    delay_ms: int = 800
    parallel: int = 3
    route: str = "allow"
    warn_identity: bool = True
    warn_extensions: bool = False
    retention_days: int = 0
    default_dns: str = ""
    record_sites: bool = False
    block_domains: tuple = ()
    manager_proxy: str = "system"
    auto_updates: bool = False
    api_enabled: bool = False
    api_port: int = 18746

    def __post_init__(self):
        for field in fields(self):
            if field.type in (bool, int) and type(getattr(self, field.name)) is not field.type:
                raise ValueError("Некорректный тип настройки.")
        if not (
            0 <= self.volume <= 100
            and 0 <= self.delay_ms <= 60000
            and 1 <= self.parallel <= 20
            and 1 <= self.api_port <= 65535
        ):
            raise ValueError("Числовая настройка вне допустимого диапазона.")
        if (
            self.retention_days not in (0, 1, 7, 14, 30, 90)
            or self.route not in ("allow", "ask", "require")
            or self.sound_pack not in ("soft", "glass", "pulse")
        ):
            raise ValueError("Неизвестный режим настройки.")
        if not isinstance(self.manager_proxy, str) or not re.fullmatch(
            r"(system|direct|[1-9][0-9]{0,18})", self.manager_proxy
        ):
            raise ValueError("Выберите маршрут запросов менеджера.")
        from .profile_resolver import server_url

        object.__setattr__(self, "default_dns", server_url(self.default_dns))
        object.__setattr__(self, "block_domains", domain_list(self.block_domains))

    @classmethod
    def load(cls, path):
        if not path.exists():
            return cls()
        if path.stat().st_size > 4 * 1024 * 1024:
            raise ValueError("Файл настроек слишком большой.")
        document = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(document, dict) or not isinstance(document.get("manager", {}), dict):
            raise ValueError("Не удалось прочитать настройки менеджера.")
        return cls(
            **{
                f.name: document["manager"][f.name]
                for f in fields(cls)
                if f.name in document.get("manager", {})
            }
        )

    def save(self, path, appearance):
        atomic_write(
            path,
            json.dumps(
                {**asdict(appearance), "manager": asdict(self)}, ensure_ascii=False, indent=2
            ).encode(),
        )

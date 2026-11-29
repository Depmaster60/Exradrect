"""Password-encrypted workspace configuration exchange using Windows CNG AES-GCM."""

import ctypes as c
from ctypes import wintypes as wt
import hashlib
import json
import secrets
from urllib.parse import urlsplit, urlunsplit
import uuid

from .model import validate

MAGIC = b"EXTRAD-CONFIG\x01"
LIMIT = 32 * 1024 * 1024
ROUNDS = 600000


class AuthInfo(c.Structure):
    _fields_ = [
        ("size", wt.ULONG),
        ("version", wt.ULONG),
        ("nonce", c.c_void_p),
        ("nonce_size", wt.ULONG),
        ("aad", c.c_void_p),
        ("aad_size", wt.ULONG),
        ("tag", c.c_void_p),
        ("tag_size", wt.ULONG),
        ("mac", c.c_void_p),
        ("mac_size", wt.ULONG),
        ("aad_count", wt.ULONG),
        ("data_count", c.c_ulonglong),
        ("flags", wt.ULONG),
    ]


def gcm(key, data, nonce, tag, encrypt):
    dll = c.WinDLL("bcrypt")
    alg, key_handle = c.c_void_p(), c.c_void_p()

    def check(status):
        if status != 0:
            raise ValueError("Неверный пароль или повреждённый файл.")

    check(dll.BCryptOpenAlgorithmProvider(c.byref(alg), "AES", None, 0))
    try:
        mode = c.create_unicode_buffer("ChainingModeGCM")
        check(dll.BCryptSetProperty(alg, "ChainingMode", mode, c.sizeof(mode), 0))
        key_bytes = c.create_string_buffer(key)
        check(dll.BCryptGenerateSymmetricKey(alg, c.byref(key_handle), None, 0, key_bytes, len(key), 0))
        try:
            nonce_buf = c.create_string_buffer(nonce)
            tag_buf = c.create_string_buffer(tag, 16)
            info = AuthInfo()
            info.size = c.sizeof(info)
            info.version = 1
            info.nonce = c.cast(nonce_buf, c.c_void_p)
            info.nonce_size = len(nonce)
            info.tag = c.cast(tag_buf, c.c_void_p)
            info.tag_size = 16
            output = c.create_string_buffer(max(1, len(data)))
            size = wt.ULONG()
            operation = dll.BCryptEncrypt if encrypt else dll.BCryptDecrypt
            check(
                operation(
                    key_handle,
                    c.create_string_buffer(data),
                    len(data),
                    c.byref(info),
                    None,
                    0,
                    output,
                    len(data),
                    c.byref(size),
                    0,
                )
            )
            return output.raw[: size.value], tag_buf.raw
        finally:
            dll.BCryptDestroyKey(key_handle)
    finally:
        dll.BCryptCloseAlgorithmProvider(alg, 0)


def seal(document, password):
    if not isinstance(password, str) or len(password) < 12:
        raise ValueError("Для нового архива нужен пароль минимум из 12 символов.")
    raw = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw) > LIMIT:
        raise ValueError("Архив настроек превышает 32 МиБ.")
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS, 32)
    ciphertext, tag = gcm(key, raw, nonce, bytes(16), True)
    return MAGIC + salt + nonce + tag + ciphertext


def unseal(path, password):
    if path.stat().st_size > LIMIT + len(MAGIC) + 44:
        raise ValueError("Архив настроек превышает 32 МиБ.")
    data = path.read_bytes()
    if not data.startswith(MAGIC) or len(data) <= len(MAGIC) + 44:
        raise ValueError("Неизвестный формат архива настроек.")
    data = data[len(MAGIC) :]
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), data[:16], ROUNDS, 32)
    raw, _ = gcm(key, data[44:], data[16:28], data[28:44], False)
    return json.loads(raw)


def portable_config(raw):
    cfg = validate(json.loads(raw))
    cfg["start_pages"] = [urlunsplit((*urlsplit(url)[:3], "", "")) for url in cfg["start_pages"]]
    return cfg


def snapshot(store):
    return {
        "format": 1,
        "profiles": [portable_config(r["config"]) for r in store.list()],
        "templates": [
            [r["name"], portable_config(r["config"])]
            for r in store.db.execute("SELECT name,config FROM templates")
        ],
        "groups": [list(r) for r in store.db.execute("SELECT name,icon,color FROM workspace_folders")],
    }


def checked(document):
    if (
        not isinstance(document, dict)
        or set(document) != {"format", "profiles", "templates", "groups"}
        or type(document["format"]) is not int
        or document["format"] != 1
    ):
        raise ValueError("Неизвестный формат архива настроек.")
    if any(not isinstance(document[k], list) for k in ("profiles", "templates", "groups")):
        raise ValueError("Некорректное содержимое архива.")
    profiles = [validate(p) for p in document["profiles"]]
    templates = []
    for entry in document["templates"]:
        if (
            not isinstance(entry, list)
            or len(entry) != 2
            or not isinstance(entry[0], str)
            or not 0 < len(entry[0].strip()) <= 120
        ):
            raise ValueError("Некорректный шаблон.")
        templates.append((entry[0], validate(entry[1])))
    groups = []
    from .workspace_ui import FOLDER_COLORS, FOLDER_ICONS

    colors = {c[0] for c in FOLDER_COLORS.values()}
    for entry in document["groups"]:
        if not isinstance(entry, list) or len(entry) != 3:
            raise ValueError("Некорректная группа.")
        name, mark, color = entry
        if (
            not isinstance(name, str)
            or name.strip() != name
            or not 0 < len(name) <= 120
            or name.casefold() in ("все папки", "все профили")
            or (mark is not None and (not isinstance(mark, str) or mark not in FOLDER_ICONS))
            or (color is not None and (not isinstance(color, str) or color not in colors))
        ):
            raise ValueError("Некорректная группа.")
        groups.append((name, mark, color))
    return profiles, templates, groups


def restore(store, document):
    profiles, templates, groups = checked(document)
    created = []
    with store.db:
        store.db.execute("BEGIN IMMEDIATE")
        names = {
            name.casefold(): name
            for (name,) in store.db.execute(
                "SELECT name FROM workspace_folders UNION SELECT json_extract(config,'$.folder') FROM profiles"
            )
        }
        for name, mark, color in groups:
            canonical = names.setdefault(name.casefold(), name)
            store.db.execute(
                "INSERT OR IGNORE INTO workspace_folders(name,icon,color) VALUES(?,?,?)",
                (canonical, mark, color),
            )
        for cfg in [*profiles, *(cfg for _, cfg in templates)]:
            cfg["folder"] = names.setdefault(cfg["folder"].casefold(), cfg["folder"])
        for cfg in profiles:
            uid = str(uuid.uuid4())
            store._insert_profile(uid, cfg)
            created.append(uid)
        for name, cfg in templates:
            store.db.execute(
                "INSERT INTO templates(id,name,config) VALUES(?,?,?)",
                (str(uuid.uuid4()), name, json.dumps(cfg, ensure_ascii=False)),
            )
    for uid in created:
        store.event("created", uid)
    return created

"""Short-lived, DPAPI-protected handoff of Windows HTTP(S) associations."""

from pathlib import Path
from urllib.parse import urlsplit
import time
import uuid

from .archives import atomic_write
from .model import validate
from .platform_win import protect, unprotect


def checked_url(url):
    if not isinstance(url, str) or any(c in url for c in ('"', chr(92))) or any(c.isspace() for c in url):
        raise ValueError("Ожидается ссылка HTTP или HTTPS.")
    address = urlsplit(url)
    if address.username is not None or address.password is not None or address.port == 0:
        raise ValueError("Ожидается ссылка HTTP или HTTPS.")
    return validate({"start_pages": [url]})["start_pages"][0]


def inbox(root):
    folder = Path(root) / "link-inbox"
    if folder.is_symlink() or folder.is_junction():
        raise ValueError("Небезопасный каталог входящих ссылок.")
    return folder


def submit(root, url):
    raw = checked_url(url).encode()
    folder = inbox(root)
    folder.mkdir(exist_ok=True)
    atomic_write(folder / (str(uuid.uuid4()) + ".urlreq"), protect(raw))


def receive(root):
    folder = inbox(root)
    for path in sorted(folder.glob("*.urlreq")):
        if path.is_symlink() or path.is_junction() or not path.is_file():
            continue
        try:
            if path.stat().st_size > 32768 or time.time() - path.stat().st_mtime > 900:
                continue
            return checked_url(unprotect(path.read_bytes()).decode())
        finally:
            path.unlink(missing_ok=True)
    return None

"""Read proxy files without allowing a malformed row to hide later rows."""
import csv
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path
from urllib.parse import quote

from .model import proxy_uri
from .proxy_library import (IMPORT_LIMIT_ERROR, MAX_IMPORT_ROWS, ProxyImportRow,
                            parse_tags, preview_proxy_row, preview_proxy_text)


MAX_FILE_BYTES = 4 * 1024 * 1024
CSV_ALIASES = {'ip': 'host', 'server': 'host', 'address': 'host', 'url': 'proxy',
               'protocol': 'scheme', 'type': 'scheme', 'user': 'username',
               'login': 'username', 'pass': 'password'}
CSV_SCHEMES = ('http', 'https', 'socks4', 'socks5', 'socks5h')


@dataclass(frozen=True)
class ProxyImportFile:
    name: str
    text: str = field(repr=False)
    csv_format: bool = False

    def preview(self, scheme='socks5', tags=''):
        if self.csv_format:
            return _preview_csv(self.text, scheme, parse_tags(tags))
        return preview_proxy_text(self.text, scheme, tags)


def load_proxy_file(path):
    path = Path(path)
    with path.open('rb') as stream:
        data = stream.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ValueError('Файл превышает 4 МиБ.')
    try:
        if data.startswith((b'\xff\xfe', b'\xfe\xff')):
            content = data.decode('utf-16')
        else:
            try:
                content = data.decode('utf-8-sig')
            except UnicodeDecodeError:
                content = data.decode('cp1251')
    except UnicodeDecodeError:
        raise ValueError('Сохраните список в UTF-8 или UTF-16 с меткой кодировки.') from None
    if '\x00' in content:
        raise ValueError('Сохраните список в UTF-8 или UTF-16 с меткой кодировки.')
    return ProxyImportFile(path.name, content, path.suffix.lower() in ('.csv', '.tsv'))


def preview_proxy_file(path, scheme='socks5', tags=''):
    return load_proxy_file(path).preview(scheme, tags)


def _lines(text):
    return ((n, raw) for n, raw in enumerate(text.splitlines(), 1)
            if (line := raw.strip()) and not line.startswith('#'))


def _cells(line, delimiter):
    # Addresses and credentials are single-line. An unclosed CSV quote must
    # only invalidate its own row and must not swallow following rows.
    try:
        return next(csv.reader((line,), delimiter=delimiter, strict=True))
    except csv.Error:
        return None


def _header(cells):
    fields = [cell.strip().casefold() for cell in (cells or ())]
    fields = [CSV_ALIASES.get(field, field) for field in fields]
    return fields if 'proxy' in fields or {'host', 'port'} <= set(fields) else None


def _headerless_fields(cells):
    if len(cells) == 1:
        return {'proxy': cells[0]}
    if 3 <= len(cells) <= 5 and (cells[0].strip().lower() in CSV_SCHEMES or len(cells) == 5):
        fields = ('scheme', 'host', 'port', 'username', 'password')
    elif 2 <= len(cells) <= 4:
        fields = ('host', 'port', 'username', 'password')
    else:
        return None
    return dict(zip(fields, cells))


def _preview_csv_row(number, cells, header, scheme, labels):
    if cells is None:
        return ProxyImportRow(number, error='Нарушен формат CSV.')
    if header:
        fields = dict(zip(header, cells)) if len(cells) == len(header) else None
    else:
        fields = _headerless_fields(cells)
    if fields is None:
        return ProxyImportRow(number, error='Проверьте количество столбцов CSV.')
    address = fields.get('proxy', '').strip()
    if not address:
        host = fields.get('host', '').strip()
        if ':' in host and not host.startswith('['):
            host = f'[{host}]'
        address = host + ':' + fields.get('port', '').strip()
    explicit_scheme = fields.get('scheme', '').strip().lower()
    return preview_proxy_row(number, address, explicit_scheme or scheme, labels,
                             fields.get('username', ''), fields.get('password', ''), bool(explicit_scheme))


def _preview_csv(text, scheme, labels):
    lines = list(islice(_lines(text), MAX_IMPORT_ROWS + 2))
    sample = lines[:12]
    if not sample:
        return []
    delimiters = (',', ';', '\t')
    for delimiter in delimiters:
        header = _header(_cells(sample[0][1], delimiter))
        if header:
            if len(header) != len(set(header)):
                return [ProxyImportRow(sample[0][0], error='В заголовке CSV повторяются названия столбцов.')]
            break
    else:
        # Prefer the separator that recognizes the most structured rows.
        # Single-field rows (complete URLs) work with all separators.
        def score(delimiter):
            cells = (_cells(line, delimiter) for _, line in sample)
            return sum(bool(c and len(c)>1 and _preview_csv_row(1, c, None, scheme, labels).item) for c in cells)
        delimiter = max(delimiters, key=score)
    if header:
        lines = lines[1:]
    if len(lines) > MAX_IMPORT_ROWS:
        raise ValueError(IMPORT_LIMIT_ERROR)
    return [_preview_csv_row(n, _cells(line, delimiter), header, scheme, labels) for n, line in lines]


def read_proxy_file(path, default_scheme):
    """Return TXT verbatim or convert a valid CSV into pasteable proxy URLs."""
    source = load_proxy_file(path)
    if not source.csv_format:
        return source.text
    lines = []
    for row in source.preview(default_scheme):
        if row.error:
            raise ValueError(f'Строка CSV {row.number}: {row.error}')
        proxy, _, _, _ = row.item
        scheme, address = proxy_uri(proxy.public()).split('://', 1)
        auth = (quote(proxy.username, safe='') + ':' + quote(proxy.password, safe='') + '@'
                if proxy.username else '')
        lines.append(f'{scheme}://{auth}{address}')
    return '\n'.join(lines)

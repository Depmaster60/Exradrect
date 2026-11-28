"""Translate interface labels, keeping stored values and user input independent."""
import json
import re
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=2)
def translator(language):
    if language != 'en':
        return str
    catalog=json.loads((Path(__file__).with_name('locales')/'en.json').read_text(encoding='utf-8'))
    def translate(label):
        if label in catalog:
            return catalog[label]
        line_error = re.fullmatch(r'Строка (CSV )?(\d+): (.+)', label)
        if line_error:
            source, number, message = line_error.groups()
            return f"{'CSV line' if source else 'Line'} {number}: {catalog.get(message,message)}"
        return label
    return translate

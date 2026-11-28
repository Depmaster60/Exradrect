"""Reference strings supplied for Windows profile presets."""
import hashlib
import re
from pathlib import Path

DATA = Path(__file__).with_name('hardware')


def extend_presets(presets):
    reference_keys = []
    existing = {(v['vendor'], v['renderer']): k for k, v in presets.items()}
    vendor = None
    for line in (DATA / 'windows-renderers.txt').read_text(encoding='utf-8-sig').splitlines():
        if not line:
            continue
        header = re.fullmatch(r'Google Inc\. \((AMD|Intel|NVIDIA)\)', line)
        if header:
            vendor = header[1]
            continue
        if vendor is None or not line.startswith('ANGLE (') or not line.endswith(')'):
            raise ValueError('Недопустимая строка справочника GPU.')
        pair = (f'Google Inc. ({vendor})', line)
        if pair in existing:
            reference_keys.append(existing[pair])
            continue
        model = line[7:].removeprefix(vendor + ', ').split(' Direct3D', 1)[0]
        model = re.sub(r' \(0x[0-9A-Fa-f]+\)$', '', model)
        key = 'ref_' + hashlib.sha256(('\n'.join(pair)).encode()).hexdigest()[:20]
        presets[key] = dict(name=model, vendor=pair[0], renderer=line, description=model,
                            webgpu_vendor=vendor.lower(), webgpu_architecture='',
                            cpu=[2,4,6,8,12,16,20,24,32], memory=[2,4,8,16,32])
        existing[pair] = key
        reference_keys.append(key)
    return reference_keys

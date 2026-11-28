"""MIDL must use the current build's TEMP, not a stale GN session path."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src'


def apply(root=ROOT):
    path=root/'build/toolchain/win/midl.py'
    source=path.read_text(encoding='utf-8')
    marker='# Exradrect: use current invocation temp paths, not stale GN sandbox paths.'
    if marker in source:return
    anchor="    env_dict = dict([item.split('=', 1) for item in env_pairs])"
    if source.count(anchor)!=1:raise ValueError('MIDL environment anchor changed')
    replacement=anchor+'''\n    # Exradrect: use current invocation temp paths, not stale GN sandbox paths.
    for key in ('TEMP', 'TMP'):
        value = os.environ.get(key)
        if value and os.path.isdir(value):
            env_dict[key] = value
'''
    backup=path.with_name(path.name+'.exradrect-temp-original')
    if not backup.exists():backup.write_bytes(path.read_bytes())
    path.write_text(source.replace(anchor,replacement,1),encoding='utf-8')
    print('MIDL current-build TEMP handling installed.')


if __name__=='__main__':apply()

"""Deterministic source distribution; no downloads or binary repackaging."""
import argparse
import compileall
import hashlib
from pathlib import Path
import zipfile

root=Path(__file__).resolve().parent.parent
parser=argparse.ArgumentParser(description='Validate the current Exradrect folder; archive only on explicit request')
parser.add_argument('--archive', action='store_true')
args=parser.parse_args()
for folder in ('exradrect', 'tests', 'tools'):
    if not compileall.compile_dir(root/folder, quiet=1):
        raise SystemExit('Compilation failed')
print('Current project validated in place: '+str(root))
if not args.archive:
    raise SystemExit(0)
output=root/'outputs'/'Exradrect-source.zip';output.parent.mkdir(exist_ok=True)
files=[]
for folder in ('exradrect','tests','tools','docs'):
    files.extend(p for p in (root/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name != 'upgrade.py')
files.extend(root/n for n in ('README.md','LICENSE','launch.cmd','AGENTS.md'))
with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for file in sorted(files):
        info=zipfile.ZipInfo(file.relative_to(root).as_posix(),(2026,11,11,0,0,0))
        info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
        z.writestr(info,file.read_bytes())
print(output)
print(hashlib.sha256(output.read_bytes()).hexdigest())

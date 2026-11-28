"""Use Chromium's quoted pinned Python in its Windows TS-proto plugin."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src'


def apply(root=ROOT):
    changes=[
        ('tools/protoc_wrapper/protoc-gen-ts_proto.bat',
         'python3 "%~dp0protoc-gen-ts_proto.py" %*',
         '"%~dp0..\\..\\third_party\\cpython3\\host\\bin\\python3.exe" "%~dp0protoc-gen-ts_proto.py" %*\nexit /b %errorlevel%'),
        ('tools/protoc_wrapper/protoc-gen-ts_proto.py',
         '  process = subprocess.run(cmd)',
         '  process = subprocess.run(cmd)\n  return process.returncode'),
        ('tools/protoc_wrapper/protoc-gen-ts_proto.py',
         '  main(sys.argv[1:])',
         '  sys.exit(main(sys.argv[1:]))'),
    ]
    for relative,before,after in changes:
        path=root/relative;source=path.read_text(encoding='utf-8')
        if after in source:continue
        if source.count(before)!=1:raise ValueError('Protoc launcher anchor changed: '+relative)
        backup=path.with_name(path.name+'.exradrect-spaces-original')
        if not backup.exists():backup.write_bytes(path.read_bytes())
        path.write_text(source.replace(before,after,1),encoding='utf-8')
    print('Pinned Python TS-proto launcher and exit-code propagation installed.')


if __name__=='__main__':apply()

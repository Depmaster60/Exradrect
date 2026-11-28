"""Build the portable Windows manager from this checkout."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    if os.name != 'nt' or sys.version_info[:2] != (3, 12) or sys.maxsize <= 2**32:
        raise SystemExit('Use Python 3.12 x64 on Windows.')
    work = ROOT / 'build' / 'windows'
    dest = ROOT / 'dist'
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onedir', '--windowed',
        '--name', 'Extrad', '--paths', str(ROOT), '--collect-data', 'exradrect',
        '--specpath', str(work), '--workpath', str(work), '--distpath', str(dest),
        str(ROOT / 'tools' / 'windows_entry.py'),
    ], cwd=ROOT, check=True)
    bundle = dest / 'Extrad'
    licenses = bundle / 'licenses'
    licenses.mkdir(exist_ok=True)
    shutil.copyfile(ROOT / 'LICENSE', licenses / 'Extrad.txt')
    shutil.copyfile(ROOT / 'exradrect' / 'assets' / 'LUCIDE-LICENSE.txt', licenses / 'Lucide.txt')
    shutil.copyfile(Path(sys.base_prefix) / 'LICENSE.txt', licenses / 'Python.txt')
    for folder in ('tcl8.6','tk8.6'):
        license_file = Path(sys.base_prefix) / 'tcl' / folder / 'license.terms'
        if license_file.is_file():
            shutil.copyfile(license_file, licenses / (folder+'.txt'))
    archive = dest / 'Extrad-Windows-x64.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as out:
        for path in sorted(bundle.rglob('*')):
            if path.is_file():
                out.write(path, path.relative_to(dest))
    print(archive)


if __name__ == '__main__':
    main()

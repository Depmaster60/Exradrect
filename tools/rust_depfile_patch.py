"""Preserve Make-escaped spaces when checking Rust dependencies against GN."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2] / 'ExradrectBuild/chromium/src'
MARKER='# Exradrect: rustc escapes spaces in Make depfiles; keep each path intact.'
HEADER=r'''# Exradrect: rustc escapes spaces in Make depfiles; keep each path intact.
FILE_RE = re.compile(r"^((?:\\ |[^# ])(?:\\ |[^ ])*):( .+)?$")


def split_dep_paths(text):
    return [part.replace(r'\ ', ' ') for part in re.split(r'(?<!\\)\s+', text.strip()) if part]


def escape_dep_path(path):
    return path.replace(' ', r'\ ')
'''


def apply(root=ROOT):
    path=root/'build/rust/gni_impl/rustc_wrapper.py'
    source=path.read_text(encoding='utf-8')
    if MARKER in source:
        print('Rust escaped-space dependency fix already installed.')
        return
    changes={
        'FILE_RE = re.compile("^([^# ][^ ]*):( .+)?$")':HEADER,
        'rhs_files = rhs_group.split()':'rhs_files = split_dep_paths(rhs_group)',
        'lhs_file = normalize_path(lhs_file, abs_build_root)':"lhs_file = escape_dep_path(normalize_path(lhs_file.replace(r'\\ ', ' '), abs_build_root))",
        'rhs_files = [normalize_path(f, abs_build_root) for f in rhs_files]':'rhs_files = [escape_dep_path(normalize_path(f, abs_build_root)) for f in rhs_files]',
        'for f in files.split()':'for f in split_dep_paths(files)',
    }
    for before,after in changes.items():
        if source.count(before)!=1:raise ValueError('Rust wrapper anchor changed; refusing to patch: '+before)
        source=source.replace(before,after,1)
    backup=path.with_name(path.name+'.exradrect-spaces-original')
    if not backup.exists():backup.write_bytes(path.read_bytes())
    path.write_text(source,encoding='utf-8')
    print('Installed Rust escaped-space dependency fix.')


if __name__=='__main__':apply()

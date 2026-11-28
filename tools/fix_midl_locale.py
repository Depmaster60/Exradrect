"""Install a reversible, locale-independent MIDL normalization for this checkout.

No comparison is disabled. Only the library-name hash and its lookup chains
are made consistent with the LCID stored in the TLB itself.
"""
import argparse
import ast
import inspect
import os
from pathlib import Path
import tempfile


def normalize_tlb_library_hash(contents):
    """Correct MIDL's user-locale-dependent ASCII library-name hash."""
    import ctypes
    import struct
    import sys

    if sys.platform != 'win32':
        return contents
    if len(contents) < 84 or contents[:8] != b'MSFT\x02\x00\x01\x00':
        raise ValueError('Unsupported MIDL type library')
    ntypes = struct.unpack_from('<I', contents, 32)[0]
    directory = 84 + 4 * ntypes
    if directory + 15 * 16 > len(contents):
        raise ValueError('Invalid TLB section directory')
    hash_offset, hash_length = struct.unpack_from('<II', contents, directory + 6 * 16)
    name_offset, name_length = struct.unpack_from('<II', contents, directory + 7 * 16)
    if (hash_length != 512 or hash_offset + hash_length > len(contents)
            or name_offset + name_length > len(contents)):
        raise ValueError('Unsupported TLB name table')
    library_offset = struct.unpack_from('<I', contents, 56)[0]
    lcid = struct.unpack_from('<I', contents, 12)[0]
    syskind = struct.unpack_from('<I', contents, 20)[0] & 15
    # Other layouts/locales remain subject to Chromium's original comparison.
    if lcid != 0x409 or syskind not in (1, 3):
        return contents
    entries = []
    offset = 0
    while offset < name_length:
        if offset + 12 > name_length:
            raise ValueError('Truncated TLB name entry')
        size = contents[name_offset + offset + 8]
        end = offset + 12 + size
        if end > name_length:
            raise ValueError('Truncated TLB name')
        old_hash = struct.unpack_from('<H', contents, name_offset + offset + 10)[0]
        entries.append((offset, old_hash, contents[name_offset + offset + 12:name_offset + end]))
        offset = (end + 3) & ~3
    if offset != name_length:
        raise ValueError('Invalid TLB name alignment')
    library = next((entry for entry in entries if entry[0] == library_offset), None)
    if library is None:
        raise ValueError('Missing library name in TLB')
    try:
        name = library[2].decode('ascii')
    except UnicodeDecodeError:
        return contents
    hasher = ctypes.OleDLL('oleaut32').LHashValOfNameSys
    hasher.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_wchar_p]
    hasher.restype = ctypes.c_ulong
    expected_hash = hasher(syskind, lcid, name) & 0xffff
    if library[1] == expected_hash:
        return contents
    # Rebuild links using the stored hashes of all other names, preserving them.
    result = bytearray(contents)
    buckets = [0xffffffff] * 128
    for offset, value, _ in entries:
        if offset == library_offset:
            value = expected_hash
            struct.pack_into('<H', result, name_offset + offset + 10, value)
        bucket = value & 127
        struct.pack_into('<I', result, name_offset + offset + 4, buckets[bucket])
        buckets[bucket] = offset
    for index, value in enumerate(buckets):
        struct.pack_into('<I', result, hash_offset + 4 * index, value)
    return bytes(result)


MARKER = '# Exradrect: normalize TLB library hash using its embedded LCID.'


def patched_source(source):
    if MARKER in source:
        return source
    anchor = 'def ZapTimestamp(filename):'
    write = "    open(filename, 'wb').write(contents)"
    if source.count(anchor) != 1 or source.count(write) != 1:
        raise ValueError('Unexpected midl.py revision; refusing to patch')
    replacement = ("    if filename.endswith('.tlb'):\n"
                   "        contents = normalize_tlb_library_hash(contents)\n" + write)
    patched = source.replace(write, replacement, 1)
    patched = patched.replace(anchor, MARKER + '\n' + inspect.getsource(normalize_tlb_library_hash) + '\n\n' + anchor, 1)
    ast.parse(patched)
    if 'filecmp.cmpfiles(' not in patched or "print('To rebaseline:')" not in patched:
        raise ValueError('MIDL comparison must remain intact')
    return patched


def atomic_write(path, data):
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--src', type=Path, default=Path('D:/Extradrect Chorme/ExradrectBuild/chromium/src'))
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    root = args.src.resolve()
    script = root / 'build/toolchain/win/midl.py'
    original = script.read_bytes()
    candidate = patched_source(original.decode('utf-8'))
    restores = []
    for relative in (
        'chrome/windows_services/elevated_tracing_service/x64/tracing_service_idl.tlb',
        'chrome/updater/app/server/win/x64/updater_legacy_idl.tlb',
    ):
        target = root / 'third_party/win_build_output/midl' / relative
        backup = Path(str(target) + '.original')
        if backup.exists():
            before = backup.read_bytes()
            if normalize_tlb_library_hash(before) != before:
                raise ValueError('Backup is not a canonical TLB: ' + str(backup))
            if normalize_tlb_library_hash(target.read_bytes()) != before:
                raise ValueError('Unrelated TLB changes; refusing restoration: ' + str(target))
            restores.append((target, before))
    print('Patch syntax and original MIDL comparison: OK')
    print('Previously replaced references eligible for restoration:', len(restores))
    if not args.apply:
        print('Check only. Use --apply to install.')
        return
    backup = script.with_name('midl.py.exradrect-original')
    if MARKER not in original.decode('utf-8'):
        if backup.exists() and backup.read_bytes() != original:
            raise ValueError('A different midl.py backup already exists')
        if not backup.exists():
            with backup.open('xb') as stream:
                stream.write(original)
        atomic_write(script, candidate.encode('utf-8'))
    for target, data in restores:
        atomic_write(target, data)
    print('Installed locale normalization; restored original TLB references.')
    print('MIDL comparisons remain enabled. Resume autoninja; compilation is not complete.')


if __name__ == '__main__':
    main()

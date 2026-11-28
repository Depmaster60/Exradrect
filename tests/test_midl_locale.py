"""Locale regression tests for the Chromium MIDL build helper."""
import ctypes
import struct
import sys
import unittest

from tools.fix_midl_locale import normalize_tlb_library_hash, patched_source


@unittest.skipUnless(sys.platform == 'win32', 'Windows OLE Automation required')
class MidlLocaleTests(unittest.TestCase):
    def fixture(self, library_locale):
        hash_name = ctypes.OleDLL('oleaut32').LHashValOfNameSys
        hash_name.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_wchar_p]
        hash_name.restype = ctypes.c_ulong
        directory = 84
        hashes = directory + 15 * 16
        names = hashes + 512
        entries = bytearray()
        buckets = [0xffffffff] * 128
        for name, locale in [('SystemTraceSessionLib', library_locale), ('StartSession', 0x409)]:
            offset = len(entries)
            value = hash_name(3, locale, name) & 0xffff
            encoded = name.encode('ascii')
            entry = struct.pack('<IIBBH', 0xffffffff, buckets[value & 127], len(encoded), 0, value) + encoded
            entries.extend(entry + b'\x57' * ((-len(entry)) % 4))
            buckets[value & 127] = offset
        data = bytearray(names + len(entries))
        data[:8] = b'MSFT\x02\x00\x01\x00'
        struct.pack_into('<I', data, 12, 0x409)
        struct.pack_into('<I', data, 20, 0x43)
        struct.pack_into('<II', data, directory + 6 * 16, hashes, 512)
        struct.pack_into('<II', data, directory + 7 * 16, names, len(entries))
        struct.pack_into('<128I', data, hashes, *buckets)
        data[names:] = entries
        return bytes(data)

    def test_russian_library_hash_matches_english_reference(self):
        reference = self.fixture(0x409)
        russian = self.fixture(0x419)
        self.assertNotEqual(russian, reference)
        self.assertEqual(normalize_tlb_library_hash(russian), reference)

    def test_canonical_output_is_unchanged(self):
        data = self.fixture(0x409)
        self.assertEqual(normalize_tlb_library_hash(data), data)

    def test_unrelated_semantic_difference_is_preserved(self):
        data = bytearray(self.fixture(0x419))
        struct.pack_into('<I', data, 24, 42)  # Type library version.
        result = normalize_tlb_library_hash(bytes(data))
        self.assertEqual(struct.unpack_from('<I', result, 24)[0], 42)
        self.assertNotEqual(result, self.fixture(0x409))

    def test_malformed_file_is_rejected(self):
        with self.assertRaises(ValueError):
            normalize_tlb_library_hash(b'not a type library')


class PatchGuardTests(unittest.TestCase):
    def test_unknown_source_is_rejected(self):
        with self.assertRaises(ValueError):
            patched_source('print("unexpected version")')

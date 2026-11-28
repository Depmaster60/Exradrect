"""Exercise upgrade/rollback with temporary sources, never the Chromium checkout."""
from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import native_persona_patch as native


class NativeUpgradeTests(unittest.TestCase):
    def test_upgrade_preserves_original_and_rejects_unknown_edits(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp, ExitStack() as stack:
            root=Path(temp)/'src';staged=Path(temp)/'staged'
            (root/'chrome').mkdir(parents=True);(root/'chrome/VERSION').write_text('MAJOR=159')
            target=root/'example.cc';target.write_bytes(b'original\n')
            stack.enter_context(patch.object(native,'STAGED',staged))
            stack.enter_context(patch.object(native,'TARGETS',('example.cc',)))
            with patch.object(native,'patch_source',lambda _,s:s+native.MARKER+'\nfirst\n'):
                native.prepare(root);native.install(root,True)
            previous=target.read_bytes();backup=target.with_name(target.name+'.exradrect-native-original')
            self.assertEqual(backup.read_bytes(),b'original\n')
            with patch.object(native,'patch_source',lambda _,s:s+native.MARKER+'\nsecond\n'):
                native.prepare(root)
                native.prepare(root)  # Repeat staging before installing upgrade.
            native.install(root,False);self.assertEqual(target.read_bytes(),previous)
            native.install(root,True);self.assertIn(b'second',target.read_bytes())
            self.assertEqual(backup.read_bytes(),b'original\n')
            native.install(root,True)  # Idempotent install.
            target.write_bytes(target.read_bytes()+b'unknown local edit\n')
            with self.assertRaises(ValueError):native.install(root,True)
            with self.assertRaises(ValueError):native.prepare(root)

    def test_conflicting_original_backup_blocks_upgrade(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp, ExitStack() as stack:
            root=Path(temp)/'src';(root/'chrome').mkdir(parents=True)
            (root/'chrome/VERSION').write_text('MAJOR=159');target=root/'example.cc';target.write_bytes(b'original')
            stack.enter_context(patch.object(native,'STAGED',Path(temp)/'staged'))
            stack.enter_context(patch.object(native,'TARGETS',('example.cc',)))
            with patch.object(native,'patch_source',lambda _,s:s+native.MARKER):native.prepare(root)
            target.with_name(target.name+'.exradrect-native-original').write_bytes(b'foreign backup')
            with self.assertRaises(ValueError):native.install(root,True)
            self.assertEqual(target.read_bytes(),b'original')

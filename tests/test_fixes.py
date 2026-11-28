import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from exradrect.credentials import save_credential, invite_to_file
from exradrect.startup import browser_setting
from exradrect.team_store import TeamStore
from exradrect.model import valid_id


class FixTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_failed_encryption_does_not_create_file(self):
        file = self.root/'owner.key'
        with patch('exradrect.credentials.protect', side_effect=RuntimeError('DPAPI failed')):
            with self.assertRaises(RuntimeError): save_credential(file, {'token':'test'})
        self.assertFalse(file.exists())

    def test_existing_key_is_never_overwritten(self):
        file = self.root/'owner.key'
        file.write_bytes(b'existing')
        with patch('exradrect.credentials.protect', return_value=b'encrypted'):
            with self.assertRaises(FileExistsError): save_credential(file, {'token':'test'})
        self.assertEqual(file.read_bytes(), b'existing')

    def test_failed_disk_flush_removes_incomplete_key(self):
        file = self.root/'owner.key'
        with patch('exradrect.credentials.protect', return_value=b'encrypted'), \
                patch('exradrect.credentials.os.fsync', side_effect=OSError('disk failure')):
            with self.assertRaises(OSError): save_credential(file, {'token':'test'})
        self.assertFalse(file.exists())

    def test_bootstrap_and_recovery_roll_back_if_key_save_fails(self):
        store = TeamStore(self.root/'team.sqlite')
        fail = Mock(side_effect=OSError('disk failure'))
        try:
            with self.assertRaises(OSError): store.bootstrap(persist=fail)
            original = store.bootstrap()['token']
            with self.assertRaises(OSError): store.recover_owner(persist=fail)
            self.assertEqual(store.authenticate(original)['role'], 'owner')
        finally:
            store.close()

    def test_failed_invitation_key_revokes_created_member(self):
        client = Mock()
        client.call.return_value = {'token':'secret','member_id':'member'}
        with patch('exradrect.credentials.protect', return_value=b'encrypted'), \
                patch('exradrect.credentials.save_credential', side_effect=OSError('disk failure')):
            with self.assertRaises(RuntimeError):
                invite_to_file(client, self.root/'new.key', 'User', 'viewer')
        self.assertEqual(client.call.call_count, 2)
        client.call.assert_called_with('revoke', member_id='member')

    def test_malformed_settings_are_preserved_and_do_not_prevent_start(self):
        path = self.root/'settings.json'
        for data in ('{broken', '[]', '{"browser":42}'):
            path.write_text(data, encoding='utf-8')
            with patch('exradrect.startup.discover_browser', return_value='detected.exe'):
                browser, warning = browser_setting(path)
            self.assertEqual(browser, 'detected.exe')
            self.assertIsNotNone(warning)
            self.assertEqual(path.read_text(encoding='utf-8'), data)

    def test_settings_unicode_and_explicit_override(self):
        path = self.root/'settings.json'
        target = str(self.root/'браузер'/'chrome.exe')
        Path(target).parent.mkdir();Path(target).write_bytes(b'fixture')
        path.write_text(json.dumps({'browser':target}, ensure_ascii=False), encoding='utf-8')
        self.assertEqual(browser_setting(path), (target, None))
        self.assertEqual(browser_setting(path, 'explicit.exe'), (str(Path('explicit.exe').resolve()), None))

    def test_missing_browser_reports_warning_and_keeps_settings(self):
        path=self.root/'settings.json';data=json.dumps({'browser':str(self.root/'missing.exe')})
        path.write_text(data,encoding='utf-8')
        browser,warning=browser_setting(path)
        self.assertEqual(browser,str(self.root/'missing.exe'));self.assertIsNotNone(warning)
        self.assertEqual(path.read_text(encoding='utf-8'),data)

    def test_relocated_core_path_is_resolved_without_rewriting_settings(self):
        path=self.root/'settings.json';old=r'D:\ExradrectBuild\chromium\src\out\Exradrect\chrome.exe'
        data=json.dumps({'browser':old});path.write_text(data,encoding='utf-8')
        target=self.root/'new-build/chromium/src/out/Exradrect/chrome.exe';target.parent.mkdir(parents=True);target.write_bytes(b'fixture')
        with patch('exradrect.startup.BUILD_ROOT',self.root/'new-build'):
            browser,warning=browser_setting(path)
        self.assertEqual(browser,str(target));self.assertIsNotNone(warning)
        self.assertEqual(path.read_text(encoding='utf-8'),data)

    def test_non_string_uuid_rejected_as_validation_error(self):
        for value in (None, 42, [], {}):
            with self.assertRaises(ValueError): valid_id(value)


if __name__ == '__main__':
    unittest.main()

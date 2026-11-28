import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from exradrect.store import Store
from exradrect.service import Profiles


class OrganizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.store = Store(self.tmp.name)
        self.ids = self.store.create_many([
            {'name':'Первый', 'tags':['старый'], 'folder':'Исходная'},
            {'name':'Второй', 'tags':['другой'], 'folder':'Исходная'}])
        self.blocked = set()
        self.service = Profiles(self.store, self)

    def idle(self, pid):
        if pid in self.blocked:
            raise ValueError('Профиль занят.')

    def tearDown(self):
        self.store.close(); self.tmp.cleanup()

    def config(self, pid):
        return json.loads(self.store.get(pid)['config'])

    def test_add_remove_replace_and_clear(self):
        self.assertEqual(self.service.organize(self.ids, tags=[' новый ', 'новый'], folder='Работа', label='QA'), 2)
        for pid in self.ids:
            cfg = self.config(pid)
            self.assertEqual(cfg['tags'][-1], 'новый')
            self.assertEqual(cfg['folder'], 'Работа')
            self.assertEqual(cfg['label'], 'QA')
            self.assertEqual(cfg['start_pages'], ['https://www.google.com/'])
            self.assertFalse(self.store.path(pid).exists())
        self.service.organize(self.ids, tag_mode='remove', tags=['новый'])
        self.assertEqual(self.config(self.ids[0])['tags'], ['старый'])
        self.service.organize(self.ids, tag_mode='replace', tags=[], folder='', label='')
        self.assertEqual(self.config(self.ids[1])['tags'], [])
        self.assertEqual(self.config(self.ids[1])['folder'], '')

    def test_noop_does_not_add_history(self):
        self.assertEqual(self.service.organize(self.ids), 0)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM history').fetchone()[0], 2)

    def test_busy_missing_and_trashed_leave_all_unchanged(self):
        before = [self.config(pid) for pid in self.ids]
        self.blocked.add(self.ids[1])
        with self.assertRaises(ValueError):
            self.service.organize(self.ids, folder='Новая')
        self.blocked.clear()
        with self.assertRaises(ValueError):
            self.service.organize([self.ids[0], '00000000-0000-0000-0000-000000000000'], folder='Новая')
        with self.store.db:
            self.store.db.execute('UPDATE profiles SET trashed=1 WHERE id=?', (self.ids[1],))
        with self.assertRaises(ValueError):
            self.service.organize(self.ids, folder='Новая')
        self.assertEqual([self.config(pid) for pid in self.ids], before)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM history').fetchone()[0], 2)

    def test_invalid_combined_tag_limit_leaves_all_unchanged(self):
        before = [self.config(pid) for pid in self.ids]
        with self.assertRaises(ValueError):
            self.service.organize(self.ids, tags=[str(i) for i in range(30)])
        self.assertEqual([self.config(pid) for pid in self.ids], before)

    def test_database_failure_rolls_back_configs_and_history(self):
        before = [self.config(pid) for pid in self.ids]
        self.store.db.execute("CREATE TRIGGER fail_second BEFORE UPDATE ON profiles WHEN OLD.id='" +
                              self.ids[1] + "' BEGIN SELECT RAISE(ABORT, 'test failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.service.organize(self.ids, folder='Новая')
        self.assertEqual([self.config(pid) for pid in self.ids], before)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM history').fetchone()[0], 2)

    def test_other_profiles_untouched_and_changes_persist(self):
        self.service.organize(self.ids[:1], tags=['QA'])
        self.store.close(); self.store = Store(self.tmp.name)
        self.assertEqual(self.config(self.ids[0])['tags'], ['старый', 'QA'])
        self.assertEqual(self.config(self.ids[1])['tags'], ['другой'])
        history = self.store.db.execute('SELECT config FROM history WHERE profile_id=? ORDER BY revision', (self.ids[0],)).fetchall()
        self.assertEqual(len(history), 2)
        self.assertEqual(json.loads(history[0][0])['tags'], ['старый'])

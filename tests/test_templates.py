import json
from pathlib import Path
import tempfile
import unittest
from exradrect.store import Store
from exradrect.templates import Templates


class TemplateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=Path.cwd())
        self.store=Store(self.tmp.name)
        self.templates=Templates(self.store)

    def tearDown(self):
        self.store.close();self.tmp.cleanup()

    def test_batch_is_settings_only_and_persistent(self):
        uid=self.templates.save('Рабочий',{'name':'Исходный','folder':'QA'})
        ids=self.templates.create(uid,'QA',3)
        self.assertEqual(len(set(ids)),3)
        self.assertEqual(json.loads(self.store.get(ids[0])['config'])['name'],'QA 001')
        self.assertTrue(all(not self.store.path(i).exists() for i in ids))
        self.store.close();self.store=Store(self.tmp.name)
        self.assertEqual(len(Templates(self.store).list()),1)

    def test_invalid_batch_does_not_partially_create(self):
        uid=self.templates.save('Шаблон',{'name':'A'})
        with self.assertRaises(ValueError):self.templates.create(uid,'x'*120,3)
        self.assertEqual(self.store.list(),[])
        with self.assertRaises(ValueError):self.templates.create(uid,'A',501)

    def test_delete_template_leaves_profiles(self):
        uid=self.templates.save('Шаблон',{'name':'A'})
        ids=self.templates.create(uid,'A',1)
        self.templates.delete(uid)
        self.assertEqual(self.templates.list(),[])
        self.assertEqual(self.store.get(ids[0])['state'],'stopped')

    def test_upgrade_v1_preserves_profiles_and_history(self):
        pid=self.store.create_many([{'name':'До обновления'}])[0]
        with self.store.db:
            self.store.db.execute('DROP TABLE templates')
            self.store.db.execute('PRAGMA user_version=1')
        self.store.close();self.store=Store(self.tmp.name)
        self.assertEqual(json.loads(self.store.get(pid)['config'])['name'],'До обновления')
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM history').fetchone()[0],1)
        self.assertEqual(self.store.db.execute('PRAGMA user_version').fetchone()[0],2)
        self.assertEqual(Templates(self.store).list(),[])

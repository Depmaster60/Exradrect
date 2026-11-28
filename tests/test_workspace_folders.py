import json
from pathlib import Path
import tempfile
import unittest

from exradrect.store import Store


class FolderChanges(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(directory.cleanup)
        self.store = Store(directory.name)
        self.addCleanup(self.store.close)

    def test_legacy_folder_rename_and_delete_preserve_profile_data_and_trash(self):
        ids = self.store.create_many([{'name':name,'folder':'Проект'} for name in ('А','Б')])
        with self.store.db:
            self.store.db.execute('UPDATE profiles SET trashed=1 WHERE id=?',(ids[1],))
        for pid in ids:
            self.store.path(pid).mkdir()
            (self.store.path(pid)/'fixture').write_bytes(b'local data')
        for name in ('Рабочие',None):
            original = 'Проект' if name else 'Рабочие'
            self.store.change_folder(original,name,'★','#996ae0')
            for pid in ids:
                row = self.store.get(pid)
                self.assertEqual(json.loads(row['config'])['folder'],name or '')
                self.assertEqual(bool(row['trashed']),pid==ids[1])
                self.assertEqual((self.store.path(pid)/'fixture').read_bytes(),b'local data')
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM history').fetchone()[0],6)
        self.assertFalse(self.store.db.execute('SELECT 1 FROM workspace_folders').fetchone())

    def test_empty_folder_and_failed_bulk_change(self):
        self.store.change_folder(None,'Работа','★','#996ae0')
        with self.assertRaises(ValueError):
            self.store.change_folder(None,'рАбота','◎','#378e72')
        ids = self.store.create_many([{'name':'А'},{'name':'Б'}])
        self.store.state(ids[1],'running')
        with self.assertRaises(ValueError):
            self.store.change_folder(None,'Тест','◎','#378e72',ids)
        self.assertEqual(json.loads(self.store.get(ids[0])['config'])['folder'],'')
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM history').fetchone()[0],2)
        rows = self.store.db.execute('SELECT name, icon FROM workspace_folders').fetchall()
        self.assertEqual([tuple(row) for row in rows],[('Работа','★')])

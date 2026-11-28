import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from exradrect.store import Store
from exradrect.service import Profiles


class TrashManyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=Path.cwd())
        self.store=Store(self.tmp.name)
        self.ids=self.store.create_many([{'name':'Первый'},{'name':'Второй'}])
        self.blocked=set()
        self.service=Profiles(self.store,self)

    def idle(self,pid,recovery=False):
        if pid in self.blocked: raise ValueError('Профиль работает.')

    def tearDown(self):
        self.store.close(); self.tmp.cleanup()

    def test_roundtrip_preserves_files_config_history_and_recovery(self):
        original=[self.store.get(pid)['config'] for pid in self.ids]
        for pid in self.ids:
            self.store.path(pid).mkdir()
            (self.store.path(pid)/'session-fixture').write_bytes(b'preserved')
        self.store.state(self.ids[0],'recovery',clean=False)
        self.assertEqual(self.service.trash_many(self.ids),self.ids)
        self.assertEqual(len(self.store.list()),0)
        self.assertEqual(len(self.store.list(True)),2)
        self.assertEqual(self.service.trash_many(self.ids,restore=True),self.ids)
        self.assertEqual([self.store.get(pid)['config'] for pid in self.ids],original)
        self.assertEqual(self.store.get(self.ids[0])['state'],'recovery')
        self.assertEqual(self.store.get(self.ids[0])['clean'],0)
        for pid in self.ids:
            self.assertEqual((self.store.path(pid)/'session-fixture').read_bytes(),b'preserved')
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM history').fetchone()[0],2)

    def test_busy_or_missing_profile_cannot_partially_delete(self):
        self.blocked.add(self.ids[1])
        with self.assertRaises(ValueError): self.service.trash_many(self.ids)
        self.blocked.clear()
        with self.assertRaises(ValueError):
            self.service.trash_many([self.ids[0],'00000000-0000-0000-0000-000000000000'])
        self.assertEqual(len(self.store.list()),2)

    def test_sql_failure_rolls_back_every_deletion(self):
        self.store.db.execute("CREATE TRIGGER fail_trash BEFORE UPDATE ON profiles WHEN OLD.id='"+
                              self.ids[1]+"' BEGIN SELECT RAISE(ABORT, 'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError): self.service.trash_many(self.ids)
        self.assertEqual(len(self.store.list()),2)
        self.assertEqual(self.store.list(True),[])

    def test_busy_restore_cannot_partially_restore(self):
        self.service.trash_many(self.ids)
        self.blocked.add(self.ids[1])
        with self.assertRaises(ValueError): self.service.trash_many(self.ids,restore=True)
        self.assertEqual(len(self.store.list(True)),2)

    def test_repeat_delete_and_restore_are_noops(self):
        self.assertEqual(self.service.trash_many(self.ids,restore=True),[])
        self.service.trash_many(self.ids)
        times=[self.store.get(pid)['modified'] for pid in self.ids]
        self.assertEqual(self.service.trash_many(self.ids),[])
        self.assertEqual([self.store.get(pid)['modified'] for pid in self.ids],times)

    def test_reopen_and_validation(self):
        for bad in ([],self.ids*2):
            with self.assertRaises(ValueError): self.service.trash_many(bad)
        self.service.trash(self.ids[0])
        self.store.close(); self.store=Store(self.tmp.name)
        self.assertEqual(len(self.store.list(True)),1)
        self.assertEqual(json.loads(self.store.list(True)[0]['config'])['name'],'Первый')

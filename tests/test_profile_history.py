import json
import tempfile
import unittest
from unittest.mock import Mock

from exradrect.service import Profiles
from exradrect.store import Store
from exradrect.ui import _read_profile_events


class ProfileHistoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(folder.name)
        self.addCleanup(self.store.close)
        self.pid = self.store.create_many([{'name':'Первый'}])[0]
        self.service = Profiles(self.store, Mock())

    def test_rotated_events_are_sorted_private_and_profile_specific(self):
        archive = self.store.root/'events.jsonl.1'
        data = [('created',self.pid,2),('private-info',self.pid,1),('created','other',3)]
        archive.write_text('bad line\n'+'\n'.join(json.dumps(dict(event=e,profile=p,time=t))
                                               for e,p,t in data), encoding='utf-8')
        events = _read_profile_events(self.store.root,self.pid)
        self.assertEqual([e[0] for e in events[1:]], [2,1])
        self.assertEqual(events[-1][2], 'Другое событие')

    def test_restore_detects_changes_during_idle_check(self):
        self.store.update(self.pid, {'name':'Второй'})
        self.service.life.idle.side_effect = lambda _:self.store.update(self.pid,{'name':'Третий'})
        with self.assertRaisesRegex(ValueError,'История изменилась'):
            self.service.restore_previous_config(self.pid,2)
        self.assertEqual(json.loads(self.store.get(self.pid)['config'])['name'],'Третий')

    def test_restore_is_logged_as_a_new_revision(self):
        self.store.update(self.pid, {'name':'Второй'})
        self.service.restore_previous_config(self.pid,2)
        self.assertEqual(json.loads(self.store.get(self.pid)['config'])['name'],'Первый')
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM history').fetchone()[0],3)
        self.assertEqual(_read_profile_events(self.store.root,self.pid)[0][2],
                         'Предыдущие настройки восстановлены')

    def test_old_proxy_without_matching_password_preserves_current_settings(self):
        managed = {'scheme':'http','host':'127.0.0.1','port':8080,'auth':'managed'}
        self.store.update(self.pid, {'name':'Прокси','proxy':managed})
        self.store.update(self.pid, {'name':'Текущий'})
        with self.assertRaisesRegex(ValueError,'Пароль прокси'):
            self.service.restore_previous_config(self.pid,3)
        self.assertEqual(json.loads(self.store.get(self.pid)['config'])['name'],'Текущий')
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM history').fetchone()[0],3)

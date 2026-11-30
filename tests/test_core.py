import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from exradrect.archives import backup, restore, inspect_zip
from exradrect.lifecycle import Lifecycle
from exradrect.model import validate, browser_arguments
from exradrect.platform_win import InstanceLock, matching_processes, protect, unprotect
from exradrect.service import Profiles
from exradrect.store import Store


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=Path.cwd());self.root=Path(self.tmp.name)
        self.store=Store(self.root);self.life=Lifecycle(self.store,sys.executable,scanner=lambda:[])
        self.service=Profiles(self.store,self.life)
        self.pid=self.store.create_many([{'name':'Первый'}])[0]

    def tearDown(self):
        self.store.close();self.tmp.cleanup()

    def test_transactional_import(self):
        with self.assertRaises(ValueError):self.store.create_many([{'name':'Второй'},{'name':''}])
        self.assertEqual(len(self.store.list()),1)

    def test_profile_saved_with_retired_hardware_reference(self):
        original = json.loads(self.store.get(self.pid)['config'])
        saved = {**original, 'hardware_id': 'ab' * 32}
        self.assertEqual(validate(saved), original)
        self.assertEqual(browser_arguments(self.root, saved), browser_arguments(self.root, original))
        self.assertIn('hardware_id', saved)
        with self.assertRaises(ValueError):
            validate({**saved, 'other_unknown_field': True})

    def test_concurrent_edits_preserve_folder_and_detect_name_conflict(self):
        original=json.loads(self.store.get(self.pid)['config'])
        self.service.edit_draft(self.pid,original,{**original,'folder':'Работа','name':'Новый'})
        self.service.edit_draft(self.pid,original,{**original,'description':'Заметка'})
        with self.assertRaises(ValueError):
            self.service.edit_draft(self.pid,original,{**original,'name':'Другое имя'})
        saved=json.loads(self.store.get(self.pid)['config'])
        self.assertEqual((saved['folder'],saved['name'],saved['description']),('Работа','Новый','Заметка'))
        self.service.trash(self.pid)
        with self.assertRaises(ValueError):
            self.service.edit_draft(self.pid,saved,{**saved,'description':'После удаления'})

    def test_reopen_and_schema(self):
        self.store.close();self.store=Store(self.root)
        self.assertEqual(json.loads(self.store.get(self.pid)['config'])['name'],'Первый')
        self.assertEqual(self.store.db.execute('PRAGMA user_version').fetchone()[0],2)

    def test_duplicate_no_session(self):
        p=self.store.path(self.pid);p.mkdir();(p/'Cookies').write_text('secret')
        new=self.service.duplicate(self.pid)
        self.assertNotEqual(new,self.pid);self.assertFalse(self.store.path(new).exists())

    def test_running_guard_and_pid_reuse(self):
        rows=[{'ProcessId':3,'ParentProcessId':0,'CreationDate':'new','CommandLine':'other'}]
        self.assertEqual(matching_processes(rows,self.store.path(self.pid),[{'ProcessId':3,'CreationDate':'old'}]),[])
        rows[0]['CommandLine']='chrome.exe "--user-data-dir='+str(self.store.path(self.pid))+'"'
        self.life.scan=lambda:rows
        with self.assertRaises(ValueError):self.life.start(self.pid)
        with self.assertRaises(ValueError):self.service.trash(self.pid)
        self.assertEqual(self.store.get(self.pid)['state'],'running')

    def test_crash_requires_recovery(self):
        self.store.state(self.pid,'running',[{'ProcessId':99999,'CreationDate':'past'}],False)
        self.life.reconcile();self.assertEqual(self.store.get(self.pid)['state'],'recovery')
        with self.assertRaises(ValueError):self.life.start(self.pid)
        self.life.recover(self.pid);self.assertEqual(self.store.get(self.pid)['state'],'stopped')

    def test_proxy_and_flags(self):
        cfg=validate({'proxy':{'scheme':'socks5','host':'::1','port':1080,'auth':'none'}})
        args=browser_arguments(self.root,cfg)
        self.assertIn('--proxy-server=socks5://[::1]:1080',args)
        self.assertIn('--proxy-bypass-list=<-loopback>',args)
        self.assertNotIn('--no-sandbox',args);self.assertFalse(any('direct://' in a for a in args))
        with self.assertRaises(ValueError):validate({'proxy':{'scheme':'socks5','host':'x','port':1080,'auth':'password'}})
        with self.assertRaises(ValueError):validate({'environment':{'canvas':'random'}})

    def test_host_injection_rejected(self):
        for host in ['a;direct://','user:password@host','a,b','--no-sandbox']:
            with self.subTest(host=host),self.assertRaises(ValueError):
                validate({'proxy':{'scheme':'http','host':host,'port':80,'auth':'none'}})

    def test_export_no_session_or_query(self):
        self.service.edit(self.pid,{'name':'Test','start_pages':['https://example.com/?token=secret#secret']})
        p=self.store.path(self.pid);p.mkdir();(p/'Cookies').write_text('SESSION_SECRET')
        dest=self.root/'export.json';self.service.export([self.pid],dest)
        self.assertNotIn('secret',dest.read_text().lower())
        self.assertNotIn('secret',(self.root/'events.jsonl').read_text().lower())

    def test_history_and_trash(self):
        self.service.edit(self.pid,{'name':'Изменён'})
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM history').fetchone()[0],2)
        for _ in range(2):
            self.service.trash(self.pid);self.assertEqual(len(self.store.list(True)),1)
            self.service.trash(self.pid,True);self.assertEqual(len(self.store.list()),1)

    def test_path_traversal(self):
        with self.assertRaises(ValueError):self.store.path('../outside')
        for path in ['../escape','data/../escape','C:/escape','data/a:stream','data/CON','data/a\\b','data/a.']:
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w') as z:z.writestr(path,'bad')
            with self.subTest(path=path),self.assertRaises(ValueError):inspect_zip(buf.getvalue())

    def test_dpapi_and_restore_twice(self):
        secret=b'SESSION_SECRET';self.assertEqual(unprotect(protect(secret)),secret)
        p=self.store.path(self.pid);p.mkdir();(p/'fixture.bin').write_bytes(secret)
        dest=self.root/'backup.exradrect';backup(self.store,self.life,self.pid,dest)
        self.assertNotIn(secret,dest.read_bytes())
        for _ in range(2):
            new=restore(self.store,self.life,dest)
            self.assertEqual((self.store.path(new)/'fixture.bin').read_bytes(),secret)
            self.assertEqual(self.store.get(new)['state'],'recovery')

    def test_tampered_backup_rejected(self):
        dest=self.root/'backup.exradrect';backup(self.store,self.life,self.pid,dest)
        content=bytearray(dest.read_bytes());content[-10]^=0xff;dest.write_bytes(content)
        with self.assertRaises(RuntimeError):restore(self.store,self.life,dest)
        self.assertEqual(len(self.store.list()),1)

    def test_profile_backup_restores_authenticated_proxy(self):
        from exradrect.proxy_check import ProxyInput
        from exradrect.proxy_vault import load_proxy

        proxy = ProxyInput('socks5', '127.0.0.1', 1080, 'fixture', 'backup-test-password')
        self.service.assign_proxy(self.pid, proxy)
        dest = self.root/'proxy-backup.exradrect'
        backup(self.store, self.life, self.pid, dest)
        self.assertNotIn(b'backup-test-password', dest.read_bytes())
        restored = restore(self.store, self.life, dest)
        cfg = json.loads(self.store.get(restored)['config'])
        self.assertEqual(load_proxy(self.store, restored, cfg['proxy']), proxy)

    def test_purge_removes_only_trashed_profile_files_history_and_secret(self):
        from exradrect.observations import path_for
        from exradrect.proxy_check import ProxyInput
        from exradrect.proxy_vault import secret_path

        self.service.assign_proxy(self.pid, ProxyInput('http', '127.0.0.1', 8080, 'fixture', 'purge-test-password'))
        directory = self.store.path(self.pid)
        directory.mkdir()
        (directory/'Cookies').write_bytes(b'fixture')
        observed = path_for(self.store, self.pid)
        observed.parent.mkdir()
        observed.write_text('{}')
        with self.assertRaises(ValueError):
            self.service.purge(self.pid)
        self.assertTrue(directory.exists())
        self.service.trash(self.pid)
        self.service.purge(self.pid)
        self.assertFalse(directory.exists())
        self.assertFalse(observed.exists())
        self.assertFalse(secret_path(self.store, self.pid).exists())
        self.assertEqual(self.store.list(True), [])
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM history WHERE profile_id=?',
                                               (self.pid,)).fetchone()[0], 0)

    def test_purge_can_resume_after_file_error_and_cannot_be_undone(self):
        from unittest.mock import patch

        self.store.path(self.pid).mkdir()
        self.service.trash(self.pid)
        with patch('exradrect.service.shutil.rmtree', side_effect=PermissionError):
            with self.assertRaises(ValueError):
                self.service.purge(self.pid)
        self.assertEqual(self.store.get(self.pid)['state'], 'purging')
        with self.assertRaises(ValueError):
            self.service.trash(self.pid, restore=True)
        self.service.purge(self.pid)
        self.assertEqual(self.store.list(True), [])
        self.assertFalse(self.store.path(self.pid).exists())

    def test_cross_process_lock(self):
        lock=InstanceLock(self.root/'manager.lock')
        try:
            code='from exradrect.platform_win import InstanceLock; InstanceLock(__import__("sys").argv[1])'
            result=subprocess.run([sys.executable,'-c',code,str(self.root/'manager.lock')],capture_output=True)
            self.assertNotEqual(result.returncode,0)
        finally:lock.close()
        lock=InstanceLock(self.root/'manager.lock');lock.close()

    def test_inventory_failure_blocks_mutations(self):
        def unavailable():raise RuntimeError('inventory unavailable')
        self.life.scan=unavailable
        with self.assertRaises(RuntimeError):self.life.start(self.pid)
        with self.assertRaises(RuntimeError):self.service.trash(self.pid)
        with self.assertRaises(RuntimeError):self.service.edit(self.pid,{'name':'No'})
        self.assertEqual(json.loads(self.store.get(self.pid)['config'])['name'],'Первый')

    def test_proxy_tcp_probe_is_not_auth_success(self):
        import socket
        from exradrect.network import probe
        with socket.socket() as server:
            server.bind(('127.0.0.1',0));server.listen()
            result=probe({'scheme':'http','host':'127.0.0.1','port':server.getsockname()[1],'auth':'none'})
            self.assertEqual(result['tcp'],'connected')
            self.assertEqual(result['authentication'],'not_tested')
            self.assertEqual(result['external_ip'],'not_tested')

    def test_invalid_import_file_preserves_existing_data(self):
        source=self.root/'input.json'
        source.write_text(json.dumps({'format':1,'profiles':[{'name':'Good'},{'environment':{'ua':'fake'}}]}))
        with self.assertRaises(ValueError):self.service.preview_import(source)
        self.assertEqual(len(self.store.list()),1)

    def test_zip_hash_mismatch(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('data/file','actual')
            z.writestr('manifest.json',json.dumps({'format':1,'platform':'win32',
                'config':validate({}),'hashes':{'data/file':'0'*64}}))
        with self.assertRaises(ValueError):inspect_zip(buf.getvalue())


if __name__=='__main__':unittest.main()

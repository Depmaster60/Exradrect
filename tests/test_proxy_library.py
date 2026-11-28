import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from exradrect.store import Store
from exradrect.proxy_library import ProxyLibrary,parse_import
from exradrect.proxy_check import parse_proxy
from exradrect.service import Profiles
from exradrect.proxy_vault import load_proxy


class ProxyLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=Store(self.temp.name);self.library=ProxyLibrary(self.store)

    def tearDown(self):self.store.close();self.temp.cleanup()

    def test_bulk_formats_and_secret_redaction(self):
        items=parse_import('host.test:1080:login:SECRET:colon{note}\nhttps://user:p%40ss@[::1]:443\n[2001:db8::1]:8080:user:pass[https://rotation.test/?key=ROTATION-SECRET]{IPv6}',tags='one, two, one')
        self.assertEqual(len(items),3);self.assertEqual(items[0][0].password,'SECRET:colon')
        self.assertEqual(items[1][0].scheme,'https');self.assertEqual(items[2][0].host,'2001:db8::1')
        self.assertEqual(self.library.add(items),(3,0))
        self.assertEqual(self.library.rows()[0]['tags'],['one','two'])
        self.assertEqual(self.library.credentials(1),items[0][0])
        self.assertNotIn('SECRET',json.dumps(self.library.rows()))
        self.store.db.execute('PRAGMA wal_checkpoint(FULL)')
        for path in Path(self.temp.name).glob('metadata.sqlite*'):
            self.assertNotIn(b'ROTATION-SECRET',path.read_bytes());self.assertNotIn(b'SECRET:colon',path.read_bytes())

    def test_dedup_uses_credentials_and_is_optional(self):
        items=parse_import('host.test:80:u:pass\nhost.test:80:u:pass\nhost.test:80:u:other','http')
        self.assertEqual(self.library.add(items),(2,1))
        self.assertEqual(self.library.add(items),(0,3))
        self.assertEqual(self.library.add(items,False),(3,0))

    def test_bad_batch_or_encrypt_failure_does_not_write_partial_rows(self):
        with self.assertRaises(ValueError):parse_import('host:80\nhost:0:login:SECRET')
        with patch('exradrect.proxy_library.protect',side_effect=[b'fixture',RuntimeError('fixture')]):
            with self.assertRaises(RuntimeError):self.library.add(parse_import('one:80\ntwo:80'))
        self.assertEqual(self.library.rows(),[])

    def test_checks_are_ignored_after_edit_and_delete(self):
        self.library.add(parse_import('host:80'))
        self.library.metadata(1,'tag','note')
        self.library.checked(1,1,{'ok':True,'external_ip':'8.8.8.8'})
        self.assertEqual(self.library.rows()[0]['result'],{})
        self.library.checked(1,2,{'ok':True,'password':'SECRET','external_ip':'8.8.8.8'})
        self.assertNotIn('password',self.library.rows()[0]['result'])
        self.library.remove([1]);self.library.checked(1,2,{'ok':False})
        self.assertEqual(self.library.rows(),[]);self.library.restore([1])
        self.assertTrue(self.library.rows()[0]['result']['ok'])

    def test_replace_and_assign_authentication_to_profile(self):
        self.library.add(parse_import('one:80'))
        proxy=parse_proxy('https://u:SECRET@two:443')
        self.library.replace(1,(proxy,[], 'new',''))
        pid=self.store.create_many([{'name':'Proxy fixture'}])[0]
        service=Profiles(self.store,type('Idle',(),{'idle':lambda *a:None})())
        service.assign_proxy(pid,self.library.credentials(1))
        endpoint=json.loads(self.store.get(pid)['config'])['proxy']
        self.assertEqual(endpoint['scheme'],'https');self.assertEqual(endpoint['auth'],'managed')
        self.assertEqual(load_proxy(self.store,pid,endpoint),proxy)

    def test_limits_and_unsupported_schemes(self):
        for text in ('','host:80\n'*501,'ssh://host:22','host:80[http://rotation.test/]'):
            with self.assertRaises(ValueError):parse_import(text)
        self.library.add(parse_import('host:80'))
        with self.assertRaises(ValueError):self.library.metadata(1,'','x'*2001)

    def test_duplicates_match_expanded_ipv6_and_survive_reopen(self):
        self.library.add(parse_import('http://[2001:0db8:0:0::1]:8080'))
        self.store.close()
        self.store = Store(self.temp.name)
        self.library = ProxyLibrary(self.store)
        self.assertEqual(self.library.add(parse_import('http://[2001:db8::1]:8080')), (0, 1))
        self.assertEqual(len(self.library.rows()), 1)


if __name__=='__main__':unittest.main()

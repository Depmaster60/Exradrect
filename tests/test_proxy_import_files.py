import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from exradrect.lifecycle import Lifecycle
from exradrect.proxy_check import parse_proxy
from exradrect.proxy_files import preview_proxy_file, read_proxy_file
from exradrect.proxy_library import parse_import, preview_proxy_text
from exradrect.proxy_vault import load_proxy
from exradrect.service import Profiles
from exradrect.store import Store


class ProxyFilesTests(TestCase):
    def test_paste_with_scheme_and_diagnostics(self):
        self.assertEqual(parse_import('https://proxy.test:443:user:secret')[0][0],
                         parse_proxy('https://user:secret@proxy.test:443/'))
        for raw,hint in [('http://user:secret@proxy.test:bad','порт'),
                         ('socks4://user:secret@proxy.test:80','User ID'),
                         ('ssh://user:secret@proxy.test:80','протокол')]:
            with self.assertRaises(ValueError) as raised:parse_import('\n'+raw)
            self.assertIn('Строка 2',str(raised.exception))
            self.assertIn(hint,str(raised.exception))
            self.assertNotIn('secret',str(raised.exception))

    def test_csv_round_trip(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/'accounts.csv'
            path.write_text('scheme;host;port;username;password\nsocks5;2001:db8::1;1080;a;"b;c@d"\n',encoding='utf-8-sig')
            proxy=parse_import(read_proxy_file(path,'http'))[0][0]
            self.assertEqual((proxy.host,proxy.port,proxy.username,proxy.password),('2001:db8::1',1080,'a','b;c@d'))
            path.write_text('proxy\nhttps://example.test:443\n',encoding='utf-16')
            self.assertEqual(parse_import(read_proxy_file(path,'http'))[0][0].scheme,'https')
            path.write_text('host,port\nexample.test,1080,unexpected')
            with self.assertRaises(ValueError):read_proxy_file(path,'http')

    def test_pasted_formats(self):
        for raw in ('example.test:1080:login:secret','login:secret@example.test:1080',
                    'http://login:secret@example.test:1080','https://login:secret@example.test:1080',
                    'socks5://login:secret@example.test:1080'):
            with self.subTest(raw=raw):
                proxy=parse_import(raw,'http')[0][0]
                self.assertEqual((proxy.host,proxy.port,proxy.username,proxy.password),('example.test',1080,'login','secret'))
        self.assertEqual(parse_proxy('socks4://user@[::1]:1080').username,'user')
        with self.assertRaises(ValueError):parse_proxy('socks4://user:password@localhost:1080')

    def test_preview_retains_valid_rows_and_redacts_invalid_rows(self):
        rows = preview_proxy_text('# прокси\n\nhttps://u:SECRET@localhost:443\nlocalhost:0:u:SECRET\n[::1]:50', tags='qa')
        self.assertEqual([row.number for row in rows], [3, 4, 5])
        self.assertEqual([row.explicit_scheme for row in rows], [True, False, False])
        self.assertEqual([row.item[0].host for row in rows if row.item], ['localhost', '::1'])
        self.assertEqual(rows[0].item[1], ['qa'])
        self.assertIn('Порт', rows[1].error)
        self.assertNotIn('SECRET', repr(rows))

    def test_headerless_csv_recovers_after_invalid_quoted_row(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'accounts.csv'
            path.write_text('localhost;1234;u;"p;a"\n"SECRET\nhttps;2001:db8::1;443\n', encoding='utf-8')
            rows = preview_proxy_file(path, 'http')
            self.assertEqual([row.number for row in rows], [1, 2, 3])
            self.assertEqual(rows[0].item[0].password, 'p;a')
            self.assertFalse(rows[0].explicit_scheme)
            self.assertEqual(rows[1].error, 'Нарушен формат CSV.')
            self.assertEqual(rows[2].item[0].host, '2001:db8::1')
            self.assertTrue(rows[2].explicit_scheme)
            self.assertNotIn('SECRET', repr(rows))

    def test_tsv_and_utf16_keep_original_line_numbers(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'accounts.tsv'
            path.write_text('# exported\nIP\tPORT\tPROTOCOL\tLOGIN\tPASSWORD\n\n192.0.2.1\t80\tHTTP\t\t\n[::1]\tbad\thttp\tuser\tSECRET\n',
                            encoding='utf-16')
            rows = preview_proxy_file(path)
            self.assertEqual([row.number for row in rows], [4, 5])
            self.assertEqual(rows[0].item[0].identity(), ('http', '192.0.2.1', 80, '', ''))
            self.assertIn('порт', rows[1].error)
            self.assertNotIn('SECRET', repr(rows))

    def test_preview_row_count_limit_ignores_csv_header_and_comments(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'accounts.csv'
            path.write_text('# старый экспорт\nhost;port\n' + 'localhost;8080\n'*500, encoding='cp1251')
            rows = preview_proxy_file(path)
            self.assertEqual(len(rows), 500)
            self.assertEqual(rows[0].number, 3)
            with path.open('a', encoding='cp1251') as stream:
                stream.write('localhost;8080\n')
            with self.assertRaisesRegex(ValueError, '500 строк'):
                preview_proxy_file(path)
        with self.assertRaisesRegex(ValueError, '500 строк'):
            preview_proxy_text('localhost:8080\n'*501)

    def test_mixed_ipv4_ipv6_paste_and_import(self):
        cases = [
            ('192.0.2.4:3128', '192.0.2.4', 3128, '', ''),
            ('192.0.2.4:3128:login:secret', '192.0.2.4', 3128, 'login', 'secret'),
            ('[2001:db8::1]:1080', '2001:db8::1', 1080, '', ''),
            ('2001:1234::1:1080', '2001:1234::1', 1080, '', ''),
            ('socks5://login:p%40ss@2001:db8::1:1080/', '2001:db8::1', 1080, 'login', 'p@ss'),
            ('2001:db8::1:2:1080:login:p@ss:word', '2001:db8::1:2', 1080, 'login', 'p@ss:word'),
            ('[2001:db8::1]:1080:login:secret', '2001:db8::1', 1080, 'login', 'secret'),
        ]
        imported = parse_import('\n'.join(case[0] for case in cases))
        for case, item in zip(cases, imported, strict=True):
            raw, *expected = case
            with self.subTest(raw=raw):
                for proxy in (parse_proxy('\ufeff' + raw + '\r\n', 'socks5'), item[0]):
                    self.assertEqual((proxy.host,proxy.port,proxy.username,proxy.password),tuple(expected))
        for raw in ('256.0.0.1:8080', '2001:db8::1', '2001:db8::1:65536', '[::1]extra:8080'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_proxy(raw)

    def test_duplicate_persists_its_own_secret(self):
        with TemporaryDirectory() as temp:
            store=Store(temp)
            try:
                proxy=parse_proxy('socks4://user@localhost:1080')
                service=Profiles(store,Lifecycle(store,'',scanner=lambda:[]))
                original=service.create_authenticated({'name':'first'},proxy)
                duplicate=service.duplicate(original)
            finally:store.close()
            store=Store(temp)
            try:
                for pid in (original,duplicate):
                    config=json.loads(store.get(pid)['config'])
                    self.assertEqual(load_proxy(store,pid,config['proxy']),proxy)
                    self.assertNotIn('username',config['proxy'])
            finally:store.close()

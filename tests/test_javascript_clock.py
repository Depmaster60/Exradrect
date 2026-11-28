"""Clock display regression in a local V8 fixture, not Chromium acceptance."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest
from exradrect.environment import commands
from exradrect.model import browser_arguments
from exradrect.proxy_geo import effective_environment,parse_geo


class JavascriptClockTests(unittest.TestCase):
    def test_one_ip_result_sets_timezone_and_language_before_navigation(self):
        result=parse_geo({'success':True,'ip':'8.8.8.8','country_code':'EE',
                          'timezone':{'id':'Europe/Tallinn'},'latitude':59.4,'longitude':24.7})
        env=effective_environment({'proxy':None,'environment':{'timezone_mode':'proxy','languages_mode':'proxy'}},result)
        self.assertIn(('Emulation.setTimezoneOverride',{'timezoneId':'Europe/Tallinn'}),commands(env))
        self.assertEqual(env['languages'],['et-EE','et','en-US','en'])
        self.assertIn('--lang=et',browser_arguments('fixture',{'environment':env}))

    @unittest.skipUnless(shutil.which('node'),'Node is required for the V8 clock fixture')
    def test_date_and_intl_follow_zone_and_dst_without_changing_utc(self):
        html=(Path(__file__).resolve().parents[1]/'exradrect/web/fingerprint.html').read_text(encoding='utf-8')
        start=html.index('const snapshot=')+len('const snapshot=')
        snapshot=html[start:html.index(';\n',start)]
        script=r'''const fs=require('node:fs'),data=JSON.parse(fs.readFileSync(0,'utf8'));
const NativeDate=Date;global.Date=class extends NativeDate{constructor(...args){super(...(args.length?args:[data.instant]))}};
const navigator={language:'et-EE',languages:['et-EE','et'],hardwareConcurrency:4,userAgent:'fixture'};
const sample=Function('navigator','location','screen','devicePixelRatio','return ('+data.snapshot+')()')(navigator,{origin:'null'},{width:1920,height:1080},1);
process.stdout.write(JSON.stringify(sample));'''
        for instant,zone,offset,local in [('2026-11-13T12:00:00.000Z','Europe/Tallinn',-120,'13/11/2026, 14:00:00'),
                                         ('2026-07-13T12:00:00.000Z','Europe/Tallinn',-180,'13/07/2026, 15:00:00'),
                                         ('2026-11-13T12:00:00.000Z','Asia/Novosibirsk',-420,'13/11/2026, 19:00:00')]:
            with self.subTest(instant=instant,zone=zone):
                environment=dict(os.environ,TZ=zone)
                completed=subprocess.run(['node','-e',script],input=json.dumps({'snapshot':snapshot,'instant':instant}),
                                         text=True,capture_output=True,check=True,timeout=10,env=environment)
                sample=json.loads(completed.stdout)
                self.assertEqual(sample['clock']['utc'],instant)
                self.assertEqual(sample['clock']['offset_minutes'],offset)
                self.assertEqual(sample['clock']['intl_local'],local)
                day,month,year=local.split(', ')[0].split('/')
                self.assertEqual(sample['clock']['date_local'],year+'-'+month+'-'+day+' '+local.split(', ')[1])
                self.assertEqual(sample['timezone'],zone)


if __name__=='__main__':unittest.main()

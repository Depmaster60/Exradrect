"""Real compiled Chromium acceptance; no external websites or accounts."""
import argparse
import json
from pathlib import Path
import tempfile
from exradrect.environment import prepare_languages
from exradrect.environment_runtime import launch_environment
from exradrect.model import browser_arguments


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--browser',default=r'D:\ExradrectBuild\chromium\src\out\Exradrect\chrome.exe')
    args=parser.parse_args()
    env={'languages':['en-GB','en'],'timezone':'Europe/London','cpu':4,'screen':{'width':1440,'height':900,'scale':1}}
    with tempfile.TemporaryDirectory(dir=Path.cwd(),prefix='environment-browser-') as temp:
        prepare_languages(temp,env)
        cfg={'environment':env,'start_pages':['https://example.invalid/']}
        switches=browser_arguments(temp,cfg)[:-1]
        controller=launch_environment(args.browser,switches,[],env,extra_args=['--headless=new'])
        try:
            session=next(iter(controller.sessions.values()))
            expression="JSON.stringify({languages:[...navigator.languages],timezone:Intl.DateTimeFormat().resolvedOptions().timeZone,cpu:navigator.hardwareConcurrency,screen:{width:screen.width,height:screen.height,scale:devicePixelRatio},ua:navigator.userAgent})"
            value=controller.protocol.call('Runtime.evaluate',{'expression':expression,'returnByValue':True},session)
            actual=json.loads(value['result']['value'])
            assert all(actual[key]==env[key] for key in env),actual
            print(json.dumps({'status':'PASS','observed':actual},ensure_ascii=False,indent=2))
        finally:
            try:
                controller.protocol.call('Browser.close',timeout=3)
                controller.process.wait(timeout=8)
            finally: controller.close()


if __name__=='__main__': main()

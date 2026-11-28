"""Disposable local real-browser API probe shared by new native acceptance tools."""
import json
import time
from exradrect.model import browser_arguments
from exradrect.environment_runtime import launch_environment
from tools.verify_contexts import audit_directory,stop_controller


class AcceptanceFailure(RuntimeError):
    def __init__(self,message,cases):
        super().__init__(message);self.cases=cases


def evaluate(core,environment,url,expression,headed=False,udp_port=None):
    controller=None
    with audit_directory() as (temp,warnings):
        try:
            args=browser_arguments(temp,{'environment':environment,
                'proxy':{'scheme':'socks5','host':'127.0.0.1','port':9,'auth':'none'} if udp_port else None},
                webrtc_udp_port=udp_port)[:-1]
            # UDP tests need no HTTP proxy: their page is strictly loopback and
            # the P2P route itself is instrumented. No production route bypass.
            if udp_port:
                args=[a for a in args if not a.startswith(('--proxy-server=','--proxy-bypass-list='))]
                args.append('--no-proxy-server')
            controller=launch_environment(str(core),args,[],{},extra_args=[] if headed else ['--headless=new'])
            session=controller.open_page(url)['sessionId'];deadline=time.monotonic()+12
            while True:
                result=controller.protocol.call('Runtime.evaluate',{'expression':"document.readyState==='complete' && location.protocol==='http:'",'returnByValue':True},session)
                if result.get('result',{}).get('value') is True:break
                if time.monotonic()>deadline:raise ValueError('Local native probe did not load')
                time.sleep(.05)
            reply=controller.protocol.call('Runtime.evaluate',{'expression':expression,'returnByValue':True,'awaitPromise':True},session,timeout=90)
            if reply.get('exceptionDetails'):raise ValueError('Native API probe failed: '+str(reply['exceptionDetails']))
            result=json.loads(reply['result']['value']);result['cleanup_warnings']=warnings
            return result
        finally:stop_controller(controller,warnings)

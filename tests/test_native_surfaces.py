import copy
import unittest
from exradrect.environment import validate_environment
from exradrect.model import browser_arguments
from exradrect.native_persona import required
from tools.verify_canvas_core import validate_cases
from tools.verify_webrtc_core import validate_case


class NativeSurfacesTests(unittest.TestCase):
    def test_modes_require_seed_proxy_gateway_and_native_acceptance(self):
        with self.assertRaises(ValueError):validate_environment({'canvas_noise':True})
        env={'canvas_noise':True,'privacy_seed':'1'*32,'webrtc':'socks5_udp'}
        self.assertEqual(required(validate_environment(env)),{'canvas_rgba8','webrtc_socks5_udp'})
        with self.assertRaises(ValueError):browser_arguments('fixture',{'environment':env},webrtc_udp_port=1234)
        cfg={'environment':env,'proxy':{'scheme':'socks5','host':'127.0.0.1','port':1081,'auth':'none'}}
        with self.assertRaises(ValueError):browser_arguments('fixture',cfg)
        args=browser_arguments('fixture',cfg,webrtc_udp_port=1234)
        self.assertIn('--exradrect-webrtc-udp-port=1234',args);self.assertIn('--exradrect-canvas-noise',args)
        cfg['proxy']['scheme']='http'
        with self.assertRaises(ValueError):browser_arguments('fixture',cfg,webrtc_udp_port=1234)

    def canvas_cases(self):
        cases=[]
        for index,digest in enumerate(('baseline','seed-a','seed-a','seed-b')):
            values={'hash':digest,'changed':40 if index else 0,'max_delta':1,
                    **{key:True for key in ('repeat','crop_equal','export_equal','dataurl_equal','raw_unchanged','transparent_unchanged','gray_unchanged')}}
            cases.append({'actual':{scope:dict(values) for scope in ('page','iframe','worker')}})
        return cases

    def test_canvas_rejects_export_disagreement_ignored_seed_and_unpatched_worker(self):
        validate_cases(self.canvas_cases())
        for index,scope,key,value in [(1,'page','export_equal',False),(1,'worker','changed',0),(3,'iframe','hash','seed-a'),(1,'page','max_delta',2)]:
            cases=self.canvas_cases();cases[index]['actual'][scope][key]=value
            with self.assertRaises(ValueError):validate_cases(cases)

    def udp_case(self):
        return {'actual':{'echo':True,'candidates':[{'type':'srflx','address':'127.0.0.1','port':12001,'protocol':'udp','relatedAddress':'0.0.0.0'}]},
                'associate_ports':[12001,12002],'origin_sources':[('127.0.0.1',12001),('127.0.0.1',12002)],'targets':[('127.0.0.1',3478)]}

    def test_webrtc_acceptance_requires_real_route_candidates_and_datachannel(self):
        validate_case(self.udp_case())
        for mutate in [lambda c:c['actual'].update(echo=False),
                       lambda c:c['actual']['candidates'][0].update(type='host'),
                       lambda c:c['actual']['candidates'][0].update(port=13000),
                       lambda c:c.update(origin_sources=[('127.0.0.1',13000)]),
                       lambda c:c['actual']['candidates'][0].update(relatedAddress='192.168.0.5')]:
            case=copy.deepcopy(self.udp_case());mutate(case)
            with self.assertRaises(ValueError):validate_case(case)
        denied={'actual':{'candidates':[]},'origin_sources':[],'targets':[]}
        validate_case(denied,True)
        denied['origin_sources']=[('127.0.0.1',13000)]
        with self.assertRaises(ValueError):validate_case(denied,True)

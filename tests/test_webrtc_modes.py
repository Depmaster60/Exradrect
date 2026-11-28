import unittest
from exradrect.environment import validate_environment
from exradrect.model import browser_arguments
from exradrect.proxy_geo import needs_timezone_lookup,effective_environment
from exradrect.native_persona import required


class WebRtcModesTests(unittest.TestCase):
    def test_disabled_requires_native_verification_and_blocks_direct_udp(self):
        env=validate_environment({'webrtc':'disabled'})
        self.assertIn('webrtc_modes',required(env))
        args=browser_arguments('fixture',{'environment':env})
        self.assertIn('--exradrect-webrtc-disabled',args)
        self.assertIn('--force-webrtc-ip-handling-policy=disable_non_proxied_udp',args)

    def test_spoof_uses_current_egress_lookup_even_without_locale_modes(self):
        cfg={'environment':{'webrtc':'spoof'}}
        self.assertTrue(needs_timezone_lookup(cfg))
        with self.assertRaises(ValueError):effective_environment(cfg)
        env=effective_environment(cfg,{'external_ip':'8.8.4.4'})
        self.assertEqual(env['webrtc_mask_ip'],'8.8.4.4')
        self.assertIn('--exradrect-webrtc-mask-ip=8.8.4.4',browser_arguments('fixture',{'environment':env}))
        self.assertIn('webrtc_modes',required(env))

    def test_invalid_or_stale_mask_cannot_be_used_in_other_modes(self):
        with self.assertRaises(ValueError):validate_environment({'webrtc':'spoof','webrtc_mask_ip':'127.0.0.1'})
        with self.assertRaises(ValueError):browser_arguments('fixture',{'environment':{'webrtc':'spoof'}})
        self.assertNotIn('webrtc_mask_ip',effective_environment({'environment':{'webrtc':'real','webrtc_mask_ip':'8.8.4.4'}}))

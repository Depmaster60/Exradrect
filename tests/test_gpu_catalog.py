import json
from pathlib import Path
import shutil
import subprocess
import unittest
from exradrect.environment import validate_environment
from exradrect.native_persona import GPU_PRESETS,gpu_choices,native_arguments
from exradrect.observations import compare


class GpuCatalogTests(unittest.TestCase):
    def test_generated_fingerprint_keeps_example_hardware_together(self):
        from unittest.mock import patch
        from exradrect.fingerprint_model import PROFILE_HARDWARE, random_environment, user_agent

        def choose(values):
            return ('amd_radeon_890m', 20, 4) if values is PROFILE_HARDWARE else values[0]

        with patch('exradrect.fingerprint_model.secrets.choice', side_effect=choose):
            environment = validate_environment(
                random_environment('159.0.8153.0', native=True, emulate_gpu=True)
            )
        self.assertEqual((environment['gpu'], environment['cpu'], environment['device_memory']),
                         ('amd_radeon_890m', 20, 4))
        self.assertNotIn('dnt', environment)
        self.assertIn('Chrome/159.0.0.0', user_agent(environment['identity']))

    def test_all_random_templates_validate_and_creation_never_falls_back_to_real(self):
        from unittest.mock import patch
        from exradrect.fingerprint_model import PROFILE_HARDWARE
        from exradrect.proxy_settings import new_environment
        self.assertGreater(len(PROFILE_HARDWARE), 100)
        for gpu, cpu, memory in PROFILE_HARDWARE:
            validate_environment({'gpu': gpu, 'cpu': cpu, 'device_memory': memory})
        with patch('exradrect.platform_win.file_version', return_value='159.0.8153.0'), \
             patch('exradrect.native_persona.capabilities', return_value=set()):
            profile = new_environment(browser='fixture.exe', randomize=True)
        self.assertIn((profile['gpu'],profile['cpu'],profile['device_memory']), PROFILE_HARDWARE)
        self.assertNotIn('hardware_sample', profile)

    def test_requested_windows_renderers_feed_webgpu_from_same_preset(self):
        requested = (
            ('AMD', 'AMD Radeon RX 7800 XT', '0000747E', 'Direct3D11 vs_5_0 ps_5_0, D3D11'),
            ('Intel', 'Intel(R) HD Graphics 515', '0000191E', 'Direct3D11 vs_5_0 ps_5_0, D3D11'),
            ('NVIDIA', 'NVIDIA GeForce GTX 750 Ti', '00001380', 'Direct3D11 vs_5_0 ps_5_0, D3D11'),
            ('NVIDIA', 'NVIDIA GeForce GTX 750 Ti', '00001380', 'Direct3D9Ex vs_3_0 ps_3_0, nvd3dumx.dll-10.18.13.5582'),
        )
        for vendor, description, device, backend in requested:
            renderer = f'ANGLE ({vendor}, {description} (0x{device}) {backend})'
            with self.subTest(renderer=renderer):
                matches = [key for key, item in gpu_choices(f'Google Inc. ({vendor})', 'Windows 11')
                           if item['renderer'] == renderer]
                self.assertEqual(len(matches), 1)
                arguments = native_arguments(validate_environment({'gpu': matches[0]}))
                self.assertIn('--exradrect-webgl-renderer=' + renderer, arguments)
                self.assertIn('--exradrect-webgpu-vendor=' + vendor.lower(), arguments)
                self.assertIn('--exradrect-webgpu-description=' + description, arguments)

    def test_pairs_and_platform_filter(self):
        pairs=set()
        for key,item in gpu_choices():
            with self.subTest(key=key):
                env=validate_environment({'gpu':key,'cpu':item['cpu'][0],'device_memory':item['memory'][0]})
                self.assertIn('--exradrect-webgl-renderer='+item['renderer'],native_arguments(env))
                self.assertIn((key,item),gpu_choices(item['vendor'],'Windows 11'))
                self.assertIn(item['description'],item['renderer'])
                pair=(item['vendor'],item['renderer']);self.assertNotIn(pair,pairs);pairs.add(pair)
        for platform in ('macOS','Android','Linux','iOS'):self.assertEqual(gpu_choices(platform=platform),[])
        self.assertEqual(gpu_choices('Apple Inc.'),[])



if __name__=='__main__':unittest.main()

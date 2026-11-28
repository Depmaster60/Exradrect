from unittest import TestCase
from unittest.mock import patch

from exradrect.proxy_check import parse_proxy
from exradrect.proxy_quick import measure_proxy


class QuickCheckTests(TestCase):
    def test_unspecified_scheme_uses_detected_route_for_each_sample(self):
        proxy = parse_proxy('192.0.2.10:1080:login:secret')
        detected = parse_proxy('socks5://login:secret@192.0.2.10:1080')
        samples = [
            {'ok': True, 'external_ip': '192.0.2.20', 'elapsed_ms': 80},
            {'ok': False, 'error_code': 'timeout'},
            {'ok': True, 'external_ip': '192.0.2.20', 'elapsed_ms': 100},
        ]
        with patch('exradrect.proxy_quick.detect_proxy', return_value=detected) as detect, \
             patch('exradrect.proxy_quick.check_proxy', side_effect=samples) as check:
            result = measure_proxy(proxy, explicit_scheme=False)
        detect.assert_called_once_with(proxy)
        self.assertEqual([call.args[0] for call in check.call_args_list], [detected]*3)
        self.assertEqual(result.state, 'Нестабильно')
        self.assertEqual(result.successful, [samples[0], samples[2]])
        self.assertEqual(result.latency_ms, 90)

    def test_explicit_scheme_and_auth_failure_are_not_retried(self):
        proxy = parse_proxy('https://login:secret@192.0.2.10:443')
        rejected = {'ok': False, 'error_code': 'proxy_auth_required_or_rejected'}
        with patch('exradrect.proxy_quick.detect_proxy') as detect, \
             patch('exradrect.proxy_quick.check_proxy', return_value=rejected) as check:
            result = measure_proxy(proxy, explicit_scheme=True)
        detect.assert_not_called()
        check.assert_called_once_with(proxy, timeout=5)
        self.assertEqual(result.state, 'С ошибкой')
        self.assertEqual(result.attempts, (rejected,))

    def test_unrecognized_endpoint_carries_safe_reason(self):
        proxy = parse_proxy('192.0.2.10:1080:login:secret')
        with patch('exradrect.proxy_quick.detect_proxy', side_effect=ValueError('Протокол не распознан.')), \
             patch('exradrect.proxy_quick.check_proxy') as check:
            result = measure_proxy(proxy, explicit_scheme=False)
        check.assert_not_called()
        self.assertEqual(result.error, 'Протокол не распознан.')
        self.assertNotIn('secret', repr(result))

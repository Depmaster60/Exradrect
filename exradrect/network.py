"""Explicit connectivity stages. This is not a Chromium traffic/leak test."""
import socket
import ssl
from .model import validate


def probe(proxy):
    validate({'proxy':proxy})
    result={'format':'valid','tcp':'not_run','tls':'not_applicable',
            'authentication':'not_tested','test_service':'not_tested',
            'external_ip':'not_tested','target_url':'not_tested',
            'scope':'manager TCP/TLS only; not browser routing'}
    if proxy is None:
        raise ValueError('У профиля нет прокси.')
    try:
        with socket.create_connection((proxy['host'],proxy['port']),timeout=5) as connection:
            result['tcp']='connected'
            if proxy['scheme']=='https':
                try:
                    with ssl.create_default_context().wrap_socket(connection,server_hostname=proxy['host']):
                        result['tls']='certificate_verified'
                except (ssl.SSLError,OSError):result['tls']='failed'
    except (OSError,TimeoutError):result['tcp']='failed'
    return result

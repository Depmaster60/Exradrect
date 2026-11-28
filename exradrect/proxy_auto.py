"""Recognize an endpoint's proxy protocol before using its credentials."""
import re
import socket
import ssl
import time

from .model import proxy_uri, validate
from .proxy_check import IPV4_TEST_HOST, TEST_HOST, parse_proxy


_SOCKS4_CONNECT = b'\x04\x01\x01\xbb\x00\x00\x00\x01\x00' + IPV4_TEST_HOST.encode() + b'\x00'
_SOCKS5_GREETING = b'\x05\x02\x00\x02'
_HTTP_GATEWAY_FAILURES = (502, 503, 504)
_PLAINTEXT_TLS_ERRORS = {
    'HTTP_REQUEST', 'PACKET_LENGTH_TOO_LONG', 'UNEXPECTED_EOF_WHILE_READING',
    'UNKNOWN_PROTOCOL', 'WRONG_VERSION_NUMBER',
}
_MESSAGES = {
    'invalid_proxy': 'Проверьте адрес и порт прокси.',
    'dns_failed': 'Не удалось найти адрес сервера. Проверьте DNS, подключение и имя хоста.',
    'connection_failed': 'Соединение не установлено. Возможна блокировка сетью или недоступность сервера.',
    'timeout': 'Сервер не ответил вовремя.',
    'proxy_tls_certificate_rejected': 'Сертификат HTTPS-прокси не прошёл проверку.',
    'proxy_tls_failed': 'Не удалось установить защищённое соединение с HTTPS-прокси.',
    'proxy_protocol_unknown': 'Не удалось определить протокол прокси. Укажите его вручную.',
}


class ProxyDetectionError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(_MESSAGES[code])


def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError()
    return remaining


def _exchange(connection, request, deadline, limit, delimiter=None):
    connection.settimeout(_remaining(deadline))
    connection.sendall(request)
    response = bytearray()
    while len(response) < limit:
        connection.settimeout(_remaining(deadline))
        chunk = connection.recv(limit-len(response))
        if not chunk:
            break
        response.extend(chunk)
        if delimiter and delimiter in response:
            break
    return bytes(response)


def _http_status(connection, target, deadline):
    authority = target + ':443'
    request = f'CONNECT {authority} HTTP/1.1\r\nHost: {authority}\r\n\r\n'.encode()
    response = _exchange(connection, request, deadline, 1024, b'\r\n')
    status_line, terminator, _ = response.partition(b'\r\n')
    status = re.fullmatch(rb'HTTP/1\.[01] ([0-9]{3})(?:[ \t].*)?', status_line)
    return int(status[1]) if status and terminator else None


def _probe_tls(connection, host, target, deadline):
    context = ssl.create_default_context()
    connection.settimeout(_remaining(deadline))
    try:
        secured = context.wrap_socket(connection, server_hostname=host)
    except ssl.SSLCertVerificationError:
        raise ProxyDetectionError('proxy_tls_certificate_rejected') from None
    except ssl.SSLError as error:
        if error.reason in _PLAINTEXT_TLS_ERRORS:
            return None
        raise ProxyDetectionError('proxy_tls_failed') from None
    with secured:
        try:
            return _http_status(secured, target, deadline) or 0
        except OSError:
            return 0


def _probe_socks(connection, scheme, deadline):
    if scheme == 'socks5':
        reply = _exchange(connection, _SOCKS5_GREETING, deadline, 2)
        return reply in (b'\x05\x00', b'\x05\x02', b'\x05\xff')
    reply = _exchange(connection, _SOCKS4_CONNECT, deadline, 8)
    return len(reply) == 8 and reply[0] == 0 and 90 <= reply[1] <= 93


def detect_proxy(proxy, timeout=3):
    """Identify HTTPS, HTTP, SOCKS5 or SOCKS4 on the same endpoint.

    The probes carry no user credentials. IPv4 and IPv6 use the socket's
    regular address resolution rather than different protocol guesses.
    """
    try:
        validate({'proxy': proxy.public()})
    except ValueError:
        raise ProxyDetectionError('invalid_proxy') from None

    plain = ('http', 'socks5', 'socks4')
    if proxy.scheme in plain:
        plain = (proxy.scheme, *(scheme for scheme in plain if scheme != proxy.scheme))
    schemes = ('https', *plain)
    end = time.monotonic() + timeout
    endpoint = (proxy.host, proxy.port)
    contacted = False
    for index, scheme in enumerate(schemes):
        if time.monotonic() >= end:
            break
        targets = (TEST_HOST, IPV4_TEST_HOST) if scheme in ('http','https') else (None,)
        tls_negotiated = False
        for target in targets:
            try:
                connection = socket.create_connection(endpoint, timeout=_remaining(end))
            except socket.gaierror:
                raise ProxyDetectionError('dns_failed') from None
            except TimeoutError:
                break
            except OSError:
                raise ProxyDetectionError('connection_failed') from None
            with connection:
                try:
                    if not contacted:
                        # Keep subsequent probes on the same address. SNI and
                        # certificate verification still use the input hostname.
                        peer = connection.getpeername()
                        address = peer[0]
                        if len(peer) == 4 and peer[3]:
                            address = f'{address}%{peer[3]}'
                        endpoint = (address, proxy.port)
                        contacted = True
                    start = time.monotonic()
                    # Allow TLS several round trips before reading CONNECT.
                    share = 0.5 if scheme == 'https' else 1/(len(schemes)-index)
                    deadline = start + (end-start)*share
                    if scheme == 'https':
                        result = _probe_tls(connection, proxy.host, target, deadline)
                        tls_negotiated = tls_negotiated or result is not None
                    elif scheme == 'http':
                        result = _http_status(connection, target, deadline)
                    else:
                        result = _probe_socks(connection, scheme, deadline)
                except OSError:
                    break
            if result is True or result in (200,407):
                detected = {**proxy.public(), 'scheme': scheme}
                return parse_proxy(proxy_uri(detected), username=proxy.username, password=proxy.password)
            if result not in _HTTP_GATEWAY_FAILURES:
                break
        if tls_negotiated:
            raise ProxyDetectionError('proxy_protocol_unknown')

    raise ProxyDetectionError('proxy_protocol_unknown' if contacted else 'timeout')

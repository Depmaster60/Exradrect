"""Loopback SOCKS5 adapter for a fixed route, optionally with local domain controls."""
import ipaddress
import select
import socket
import socketserver
import threading
import ssl
from .proxy_check import exact,http_tunnel,socks_tunnel,ProxyFailure


class RelayServer(socketserver.ThreadingTCPServer):
    daemon_threads=True
    block_on_close=False
    allow_reuse_address=False
    request_queue_size=32

    def handle_error(self,*args):
        pass  # Request/credential details never enter stderr or event logs.


class AuthProxyRelay:
    def __init__(self,upstream,*,activity=None,profile=None,blocked=(),dns=''):
        if upstream is None and not (dns or blocked or (activity is not None and profile)):
            raise ValueError('Для прямого маршрута требуются настройки профиля.')
        if upstream is not None and upstream.scheme not in ('http','https','socks4','socks5'): raise ValueError('Адаптер поддерживает HTTP, HTTPS, SOCKS4 и SOCKS5.')
        self.activity,self.profile=activity,profile
        self.blocked=frozenset(blocked)
        self.resolver=None
        self.last_error_code=None
        self.diagnostics={'dns':'not_run','tcp':'not_run','authentication':'not_run','proxy_tls':'not_run'}
        self.upstream=upstream; self.sockets=set(); self.lock=threading.Lock(); self.stopping=threading.Event()
        self.capacity=threading.BoundedSemaphore(64)
        relay=self
        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                if not relay.capacity.acquire(blocking=False): return
                try: relay.handle(self.request)
                finally: relay.capacity.release()
        self.server=RelayServer(('127.0.0.1',0),Handler)
        if dns:
            from .profile_resolver import Resolver
            try:self.resolver=Resolver(dns,upstream)
            except Exception:
                self.server.server_close();raise
        self.endpoint={'scheme':'socks5','host':'127.0.0.1','port':self.server.server_address[1],'auth':'none'}
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':0.1},daemon=True,name='authenticated-proxy')
        self.thread.start()

    def _track(self,connection):
        with self.lock:
            if self.stopping.is_set():
                connection.close(); raise OSError('Relay stopped')
            self.sockets.add(connection)

    def handle(self,client):
        ticket=None
        sent=received=0
        upstream=None; established=False;result={'dns':'not_run','tcp':'not_run','authentication':'not_run','proxy_tls':'not_run'}
        try:
            self._track(client); client.settimeout(10)
            version,count=exact(client,2)
            if version!=5 or count==0: return
            methods=exact(client,count)
            if 0 not in methods:
                client.sendall(b'\x05\xff'); return
            client.sendall(b'\x05\x00')
            version,command,reserved,atyp=exact(client,4)
            if version!=5 or command not in (1,3) or reserved!=0: raise ProxyFailure('unsupported_command')
            if atyp==1: host=str(ipaddress.ip_address(exact(client,4)))
            elif atyp==4: host=str(ipaddress.ip_address(exact(client,16)))
            elif atyp==3: host=exact(client,exact(client,1)[0]).decode('ascii')
            else: raise ProxyFailure('unsupported_address')
            port=int.from_bytes(exact(client,2),'big')
            if command==3:
                self._udp_associate(client,host,port);established=True;return
            if not port or not host or any(ord(c)<33 for c in host): raise ProxyFailure('invalid_target')
            if self.activity is not None:
                allowed,ticket=self.activity.begin(self.profile,host)
                if not allowed:raise ProxyFailure('domain_blocked')
            if self.blocked:
                from .manager_settings import domain_name
                parts=domain_name(host).split('.')
                if any('.'.join(parts[i:]) in self.blocked for i in range(len(parts))):
                    if ticket:self.activity.record(ticket,'blocked')
                    raise ProxyFailure('domain_blocked')
            if self.resolver:
                host=self.resolver.resolve(host,ipv4_only=self.upstream is not None and self.upstream.scheme=='socks4')
            # An assigned upstream has exactly one next hop, including on handshake failure.
            next_hop=(self.upstream.host,self.upstream.port) if self.upstream is not None else (host,port)
            upstream=socket.create_connection(next_hop,timeout=10)
            result.update(dns='resolved',tcp='connected')
            if self.upstream is not None and self.upstream.scheme=='https':
                plain=upstream
                try:upstream=ssl.create_default_context().wrap_socket(plain,server_hostname=self.upstream.host)
                except Exception:plain.close();raise
                result['proxy_tls']='certificate_verified'
            self._track(upstream)
            if self.upstream is not None:
                if self.upstream.scheme in ('http','https'): http_tunnel(upstream,self.upstream,result,host,port)
                else: socks_tunnel(upstream,self.upstream,result,host,port)
            self.diagnostics=result.copy()
            if ticket:self.activity.record(ticket,'connections')
            client.sendall(b'\x05\x00\x00\x01'+bytes(6)); established=True
            client.settimeout(10); upstream.settimeout(10)
            while not self.stopping.is_set():
                has_tls_data = isinstance(upstream, ssl.SSLSocket) and upstream.pending()
                readable, _, _ = select.select([client, upstream], [], [], 0 if has_tls_data else 1)
                if has_tls_data and upstream not in readable:
                    readable.append(upstream)
                for source in readable:
                    if isinstance(source, ssl.SSLSocket):
                        # The TLS record may be a session ticket. Keep forwarding
                        # client traffic while waiting for upstream application data.
                        timeout = source.gettimeout()
                        source.setblocking(False)
                        try:
                            data = source.recv(65536)
                        except ssl.SSLWantReadError:
                            continue
                        finally:
                            source.settimeout(timeout)
                    else:
                        data = source.recv(65536)
                    if not data: return
                    (upstream if source is client else client).sendall(data)
                    if ticket:
                        if source is client:sent+=len(data)
                        else:received+=len(data)
        except (OSError,ValueError,ProxyFailure) as error:
            if not established:
                if isinstance(error, ssl.SSLCertVerificationError):
                    result['proxy_tls'] = 'failed'
                    self.last_error_code = 'proxy_tls_certificate_rejected'
                elif isinstance(error, ProxyFailure):
                    self.last_error_code = error.code
                elif isinstance(error, socket.gaierror):
                    result['dns'] = 'failed'
                    self.last_error_code = 'dns_failed'
                else:
                    if result['tcp'] == 'not_run':
                        result['tcp'] = 'failed'
                    self.last_error_code = 'timeout' if isinstance(error, TimeoutError) else 'connection_failed'
                self.diagnostics = result.copy()
                try: client.sendall(b'\x05\x01\x00\x01'+bytes(6))
                except OSError: pass
        finally:
            if ticket and (sent or received):self.activity.record(ticket,sent=sent,received=received)
            for connection in (client,upstream):
                if connection is not None:
                    with self.lock: self.sockets.discard(connection)
                    connection.close()

    def _udp_associate(self,client,requested_host,requested_port):
        from .socks_udp import SocksUdpAssociation,unpack_datagram,encode_address
        if self.upstream is None or self.upstream.scheme!='socks5':raise ProxyFailure('udp_requires_socks5')
        try:requested=ipaddress.ip_address(requested_host)
        except ValueError:raise ProxyFailure('invalid_udp_client') from None
        peer=client.getpeername()[0]
        if not requested.is_unspecified and str(requested)!=peer:raise ProxyFailure('invalid_udp_client')
        association=None;local=None
        try:
            association=SocksUdpAssociation(self.upstream,timeout=3)
            self._track(association.control);self._track(association.udp)
            local=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);local.bind(('127.0.0.1',0));self._track(local)
            client.sendall(b'\x05\x00\x00'+encode_address('127.0.0.1',local.getsockname()[1]))
            endpoint=(peer,requested_port) if requested_port else None
            while not self.stopping.is_set() and association.alive():
                ready,_,_=select.select([client,local,association.udp,association.control],[],[],.2)
                if client in ready or association.control in ready:return
                if local in ready:
                    packet,source=local.recvfrom(65535)
                    if source[0]!=peer or (endpoint and source!=endpoint):continue
                    try:unpack_datagram(packet)
                    except (ProxyFailure,UnicodeError):continue
                    if endpoint is None:endpoint=source
                    association.send(packet)
                if association.udp in ready and endpoint:
                    try:packet=association.receive()
                    except ProxyFailure:continue
                    local.sendto(packet,endpoint)
        finally:
            for connection in (local,association.control if association else None,association.udp if association else None):
                if connection:
                    with self.lock:self.sockets.discard(connection)
                    connection.close()
            if association:association.close()

    def close(self):
        if self.stopping.is_set(): return
        self.stopping.set(); self.server.shutdown(); self.server.server_close()
        with self.lock: connections=list(self.sockets)
        for connection in connections:
            try: connection.shutdown(socket.SHUT_RDWR)
            except OSError: pass
            connection.close()
        self.thread.join(timeout=2)
        if self.resolver:self.resolver.close()

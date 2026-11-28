"""SOCKS5 UDP ASSOCIATE transport; the TCP control channel owns its lifetime."""
import ipaddress
import select
import socket
import struct
import threading
import time
from .proxy_check import exact,ProxyFailure


def udp_error_text(error):
    """Safe actionable diagnostics, without endpoints or credentials."""
    code=error.code if isinstance(error,ProxyFailure) else 'dns_failed' if isinstance(error,socket.gaierror) else 'timeout' if isinstance(error,TimeoutError) else 'connection_failed' if isinstance(error,OSError) else 'invalid_response'
    reasons={
        'socks_auth_method_rejected':'Сервер отклонил способ авторизации SOCKS5.',
        'socks_credentials_rejected':'Сервер отклонил логин или пароль SOCKS5.',
        'socks_udp_reply_1':'SOCKS5 сообщил внутреннюю ошибку при создании UDP-ассоциации (REP 0x01).',
        'socks_udp_reply_2':'Правила SOCKS5 запрещают UDP-ассоциацию (REP 0x02).',
        'socks_udp_reply_3':'SOCKS5 сообщил, что сеть недоступна (REP 0x03).',
        'socks_udp_reply_4':'SOCKS5 сообщил, что узел недоступен (REP 0x04).',
        'socks_udp_reply_5':'SOCKS5 сообщил об отказе соединения (REP 0x05).',
        'socks_udp_reply_6':'SOCKS5 сообщил об истечении TTL (REP 0x06).',
        'socks_udp_reply_7':'Сервер не поддерживает команду UDP ASSOCIATE (REP 0x07). Нужен прокси с поддержкой SOCKS5 UDP.',
        'socks_udp_reply_8':'SOCKS5 не поддерживает запрошенный тип адреса (REP 0x08).',
        'invalid_socks_response':'Сервер вернул некорректный ответ SOCKS5.',
        'unexpected_eof':'Сервер закрыл соединение до завершения UDP ASSOCIATE.',
        'invalid_udp_relay':'Сервер не вернул пригодный порт UDP-реле.',
        'dns_failed':'Не удалось определить адрес прокси или его UDP-реле.',
        'timeout':'Сервер не ответил вовремя. Это ещё не доказывает отсутствие поддержки UDP.',
        'connection_failed':'Не удалось подключиться к прокси или его UDP-реле.',
    }
    return reasons.get(code,'Не удалось создать UDP-ассоциацию SOCKS5.')+'\nБраузер не запущен; прямой UDP не включён. Для запуска без STUN через прокси выберите WebRTC «Переадресация» (без прямого UDP).'


def encode_address(host,port):
    if type(port) is not int or not 0<=port<=65535:raise ProxyFailure('invalid_udp_port')
    try:
        address=ipaddress.ip_address(host)
        data=bytes((1 if address.version==4 else 4,))+address.packed
    except ValueError:
        encoded=host.encode('idna')
        if not 1<=len(encoded)<=255 or any(c<=32 for c in encoded):raise ProxyFailure('invalid_udp_address')
        data=b'\x03'+bytes((len(encoded),))+encoded
    return data+struct.pack('!H',port)


def decode_address(data,offset=0):
    if len(data)<=offset:raise ProxyFailure('invalid_udp_packet')
    kind=data[offset];offset+=1
    if kind in (1,4):
        size=4 if kind==1 else 16
        if len(data)<offset+size+2:raise ProxyFailure('invalid_udp_packet')
        host=str(ipaddress.ip_address(data[offset:offset+size]));offset+=size
    elif kind==3:
        if len(data)<=offset:raise ProxyFailure('invalid_udp_packet')
        size=data[offset];offset+=1
        if size==0 or len(data)<offset+size+2:raise ProxyFailure('invalid_udp_packet')
        host=data[offset:offset+size].decode('ascii');offset+=size
    else:raise ProxyFailure('invalid_udp_packet')
    return host,int.from_bytes(data[offset:offset+2],'big'),offset+2


def pack_datagram(host,port,payload):return b'\x00\x00\x00'+encode_address(host,port)+payload


def unpack_datagram(packet):
    # Fragment reassembly is deliberately unsupported, as permitted by RFC1928.
    if len(packet)<4 or packet[:3]!=b'\x00\x00\x00':raise ProxyFailure('invalid_or_fragmented_udp_packet')
    host,port,offset=decode_address(packet,3)
    return host,port,packet[offset:]


class SocksUdpAssociation:
    def __init__(self,proxy,timeout=5):
        if proxy.scheme!='socks5':raise ValueError('UDP ASSOCIATE требует SOCKS5 upstream.')
        self.control=None;self.udp=None;self.closed=threading.Event()
        try:
            self.control=socket.create_connection((proxy.host,proxy.port),timeout=timeout)
            method=2 if proxy.username else 0
            self.control.sendall(bytes((5,1,method)))
            if exact(self.control,2)!=bytes((5,method)):raise ProxyFailure('socks_auth_method_rejected')
            if method==2:
                user=proxy.username.encode();password=proxy.password.encode()
                if not 1<=len(user)<=255 or not 1<=len(password)<=255:raise ProxyFailure('invalid_credentials')
                self.control.sendall(bytes((1,len(user)))+user+bytes((len(password),))+password)
                if exact(self.control,2)!=b'\x01\x00':raise ProxyFailure('socks_credentials_rejected')
            self.control.sendall(b'\x05\x03\x00\x01'+bytes(6))
            version,status,reserved,kind=exact(self.control,4)
            if version!=5 or reserved!=0:raise ProxyFailure('invalid_socks_response')
            if status!=0:raise ProxyFailure('socks_udp_reply_'+str(status))
            if kind in (1,4):raw=bytes((kind,))+exact(self.control,4 if kind==1 else 16)+exact(self.control,2)
            elif kind==3:
                length=exact(self.control,1);raw=bytes((kind,))+length+exact(self.control,length[0])+exact(self.control,2)
            else:raise ProxyFailure('invalid_socks_address')
            host,port,_=decode_address(raw)
            if not port:raise ProxyFailure('invalid_udp_relay')
            try:
                if ipaddress.ip_address(host).is_unspecified:host=self.control.getpeername()[0]
            except ValueError:pass
            # Only the upstream's relay is resolved; target hostnames stay framed.
            addresses=socket.getaddrinfo(host,port,socket.AF_UNSPEC,socket.SOCK_DGRAM)
            family,_,_,_,endpoint=addresses[0]
            self.udp=socket.socket(family,socket.SOCK_DGRAM);self.udp.settimeout(timeout)
            self.udp.connect(endpoint)
            self.control.settimeout(None)
        except Exception:
            self.close();raise

    def alive(self):
        if self.closed.is_set():return False
        try:
            readable,_,_=select.select([self.control],[],[],0)
            # Control EOF or unexpected data ends the association; never reuse it.
            if readable:self.close();return False
            return True
        except (OSError,ValueError):self.close();return False

    def send(self,packet):
        unpack_datagram(packet)
        if not self.alive():raise ProxyFailure('udp_control_closed')
        self.udp.send(packet)

    def receive(self):
        if not self.alive():raise ProxyFailure('udp_control_closed')
        packet=self.udp.recv(65535);unpack_datagram(packet);return packet

    def close(self):
        self.closed.set()
        for connection in (self.udp,self.control):
            if connection:
                try:connection.close()
                except OSError:pass


class WebRtcUdpGateway:
    """Loopback-only framed UDP for native P2P sockets, one association per client."""
    def __init__(self,proxy):
        if proxy.scheme!='socks5':raise ValueError('WebRTC UDP требует SOCKS5 с UDP ASSOCIATE.')
        self.proxy=proxy;self.closed=threading.Event();self.clients={};self.lock=threading.Lock()
        self.socket=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.socket.bind(('127.0.0.1',0));self.socket.settimeout(.2)
        self.port=self.socket.getsockname()[1]
        self.thread=threading.Thread(target=self._run,daemon=True,name='webrtc-udp-gateway');self.thread.start()

    def _run(self):
        while not self.closed.is_set():
            try:packet,source=self.socket.recvfrom(65535)
            except socket.timeout:continue
            except OSError:return
            if source[0]!='127.0.0.1':continue
            try:unpack_datagram(packet)
            except (ProxyFailure,UnicodeError):continue
            with self.lock:
                state=self.clients.get(source)
                if state is None:
                    if len(self.clients)>=64:continue
                    # First packet is retained while auth/association is established.
                    import queue
                    state={'queue':queue.Queue(maxsize=64)};self.clients[source]=state
                    threading.Thread(target=self._client,args=(source,state),daemon=True,name='webrtc-udp-associate').start()
                try:state['queue'].put_nowait(packet)
                except Exception:pass

    def _client(self,source,state):
        association=None
        try:
            association=SocksUdpAssociation(self.proxy,timeout=2)
            with self.lock:state['association']=association
            last=time.monotonic()
            while not self.closed.is_set() and association.alive() and time.monotonic()-last<120:
                while not state['queue'].empty():
                    association.send(state['queue'].get_nowait());last=time.monotonic()
                readable,_,_=select.select([association.udp,association.control],[],[],.05)
                if association.control in readable:return
                if association.udp in readable:
                    try:packet=association.receive()
                    except ProxyFailure:continue
                    self.socket.sendto(packet,source);last=time.monotonic()
        except (OSError,ProxyFailure,ValueError,UnicodeError):pass
        finally:
            if association:association.close()
            with self.lock:self.clients.pop(source,None)

    def close(self):
        self.closed.set();self.socket.close()
        with self.lock:associations=[s.get('association') for s in self.clients.values()]
        for association in associations:
            if association:association.close()
        self.thread.join(timeout=2)

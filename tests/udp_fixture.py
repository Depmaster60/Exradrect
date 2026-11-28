"""Instrumented local SOCKS5 UDP server, echo/STUN origin; no external network."""
import ipaddress
import select
import socket
import socketserver
import struct
import threading
from exradrect.proxy_check import exact
from exradrect.socks_udp import pack_datagram,unpack_datagram


class UdpFixture:
    def __init__(self,*,stun=False,deny=False):
        self.closed=threading.Event();self.targets=[];self.origin_sources=[];self.associate_ports=[];self.controls=[];self.relays=[]
        self.deny=deny;self.stun=stun
        self.origin=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);self.origin.bind(('127.0.0.1',0));self.origin.settimeout(.1)
        threading.Thread(target=self._origin,daemon=True).start()
        fixture=self
        class Server(socketserver.ThreadingTCPServer):
            daemon_threads=True;block_on_close=False;allow_reuse_address=False
            def handle_error(self,*_):pass
        class Control(socketserver.BaseRequestHandler):
            def handle(self):fixture._control(self.request)
        self.server=Server(('127.0.0.1',0),Control)
        threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.05},daemon=True).start()

    def proxy(self):
        from exradrect.proxy_check import ProxyInput
        return ProxyInput('socks5','127.0.0.1',self.server.server_address[1],'account','TEST-PASSWORD')

    def _origin(self):
        while not self.closed.is_set():
            try:packet,source=self.origin.recvfrom(65535)
            except socket.timeout:continue
            except OSError:return
            self.origin_sources.append(source)
            if self.stun:
                if len(packet)<20 or packet[:2]!=b'\x00\x01' or packet[4:8]!=b'\x21\x12\xa4\x42':continue
                port=source[1]^0x2112
                address=int(ipaddress.ip_address(source[0]))^0x2112a442
                attribute=struct.pack('!HHBBHI',0x0020,8,0,1,port,address)
                reply=b'\x01\x01'+struct.pack('!H',len(attribute))+packet[4:20]+attribute
            else:reply=b'echo:'+packet
            try:self.origin.sendto(reply,source)
            except OSError:return

    def _control(self,connection):
        connection.settimeout(3);udp=None;done=threading.Event()
        try:
            if exact(connection,3)!=b'\x05\x01\x02':return
            connection.sendall(b'\x05\x02')
            if exact(connection,1)!=b'\x01':return
            user=exact(connection,exact(connection,1)[0]);password=exact(connection,exact(connection,1)[0])
            if (user,password)!=(b'account',b'TEST-PASSWORD'):connection.sendall(b'\x01\x01');return
            connection.sendall(b'\x01\x00')
            if exact(connection,10)!=b'\x05\x03\x00\x01'+bytes(6):return
            if self.deny:connection.sendall(b'\x05\x07\x00\x01'+bytes(6));return
            udp=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);udp.bind(('127.0.0.1',0));udp.settimeout(.1)
            self.relays.append(udp);self.associate_ports.append(udp.getsockname()[1]);self.controls.append(connection)
            connection.sendall(b'\x05\x00\x00\x01\x7f\x00\x00\x01'+udp.getsockname()[1].to_bytes(2,'big'))
            def datagrams():
                client=None
                while not self.closed.is_set() and not done.is_set():
                    try:packet,source=udp.recvfrom(65535)
                    except socket.timeout:continue
                    except OSError:return
                    try:
                        if client is None:client=source
                        if source==client:
                            host,port,payload=unpack_datagram(packet);self.targets.append((host,port))
                            if host=='udp-target.invalid':host='127.0.0.1'
                            udp.sendto(payload,(host,port))
                        else:udp.sendto(pack_datagram(source[0],source[1],packet),client)
                    except Exception:continue
            threading.Thread(target=datagrams,daemon=True).start()
            while not self.closed.is_set():
                readable,_,_=select.select([connection],[],[],.1)
                if readable:return
        except Exception:pass
        finally:
            done.set()
            if udp:udp.close()

    def close(self):
        self.closed.set()
        for connection in [self.origin,*self.controls,*self.relays]:
            try:connection.close()
            except OSError:pass
        self.server.shutdown();self.server.server_close()

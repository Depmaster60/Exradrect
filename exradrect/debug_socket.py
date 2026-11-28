"""Loopback-only DevTools WebSocket; preserves normal Chromium automation flags."""
import base64
import ctypes
import hashlib
import hmac
import http.client
import json
import os
import socket
import struct
import threading
import time
from urllib.parse import urlsplit

LIMIT=8*1024*1024


def listener_pid(port):
    """Get the owner of the exact IPv4 loopback listener; reject wildcard binds."""
    class Row(ctypes.Structure):
        _fields_=[(name,ctypes.c_uint32) for name in ('state','local_address','local_port','remote_address','remote_port','pid')]
    api=ctypes.WinDLL('iphlpapi',use_last_error=True)
    api.GetExtendedTcpTable.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint32),ctypes.c_int,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_uint32]
    api.GetExtendedTcpTable.restype=ctypes.c_uint32
    size=ctypes.c_uint32(0)
    for _ in range(4):
        buffer=ctypes.create_string_buffer(size.value) if size.value else None
        result=api.GetExtendedTcpTable(buffer,ctypes.byref(size),False,socket.AF_INET,3,0)
        if result==122:continue
        if result:raise OSError(result,'Cannot verify the loopback debugger listener')
        raw=buffer.raw;count=struct.unpack_from('=I',raw)[0]
        for index in range(count):
            row=Row.from_buffer_copy(raw,4+index*ctypes.sizeof(Row))
            if socket.ntohs(row.local_port&65535)==port:
                if socket.inet_ntoa(struct.pack('=I',row.local_address))!='127.0.0.1':raise OSError('Debugger did not bind exclusively to loopback')
                return row.pid
        return None
    raise OSError('TCP owner table kept changing')


def choose_port():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as connection:
        connection.bind(('127.0.0.1',0));return connection.getsockname()[1]


class DebugSocket:
    def __init__(self,port,path):
        self.socket=socket.create_connection(('127.0.0.1',port),timeout=3);self.lock=threading.Lock()
        try:
            key=base64.b64encode(os.urandom(16)).decode()
            self.socket.sendall(('GET '+path+' HTTP/1.1\r\nHost: 127.0.0.1:'+str(port)+
                '\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: '+key+'\r\n\r\n').encode('ascii'))
            headers=bytearray()
            while not headers.endswith(b'\r\n\r\n'):
                if len(headers)>16384:raise OSError('Debugger handshake too large')
                headers.extend(self.exact(1))
            lines=headers.decode('ascii').split('\r\n')
            if lines[0].split(' ',2)[:2]!=['HTTP/1.1','101']:raise OSError('Debugger WebSocket handshake rejected')
            fields={key.strip().lower():value.strip() for line in lines[1:] if ':' in line for key,value in [line.split(':',1)]}
            expected=base64.b64encode(hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
            if not hmac.compare_digest(fields.get('sec-websocket-accept',''),expected):raise OSError('Invalid debugger handshake')
            if fields.get('upgrade','').lower()!='websocket' or 'upgrade' not in [value.strip() for value in fields.get('connection','').lower().split(',')]:raise OSError('Invalid debugger upgrade')
            self.socket.settimeout(None)
        except Exception:self.close();raise

    def exact(self,size):
        output=bytearray()
        while len(output)<size:
            data=self.socket.recv(size-len(output))
            if not data:raise OSError('Debugger socket closed')
            output.extend(data)
        return bytes(output)

    def send(self,payload,opcode=1):
        if len(payload)>LIMIT:raise OSError('Debugger frame too large')
        mask=os.urandom(4);length=len(payload)
        prefix=bytes((0x80|opcode,0x80|(length if length<126 else 126 if length<65536 else 127)))
        if length>=126:prefix+=struct.pack('!H' if length<65536 else '!Q',length)
        masked=bytes(value^mask[index%4] for index,value in enumerate(payload))
        with self.lock:self.socket.sendall(prefix+mask+masked)

    def receive(self):
        message=bytearray();fragmented=False
        while True:
            first,second=self.exact(2);final=bool(first&128);opcode=first&15
            if first&0x70 or second&128:raise OSError('Invalid debugger WebSocket framing')
            size=second&127
            if size==126:size=struct.unpack('!H',self.exact(2))[0]
            elif size==127:size=struct.unpack('!Q',self.exact(8))[0]
            if size>LIMIT or len(message)+size>LIMIT:raise OSError('Debugger message too large')
            if opcode>=8 and (not final or size>125):raise OSError('Invalid debugger control frame')
            payload=self.exact(size)
            if opcode==8:raise OSError('Debugger socket closed')
            if opcode==9:self.send(payload,10);continue
            if opcode==10:continue
            if opcode==1:
                if fragmented:raise OSError('Unexpected debugger text frame')
            elif opcode!=0 or not fragmented:raise OSError('Unexpected debugger continuation')
            message.extend(payload)
            if final:return message.decode('utf-8')
            fragmented=True

    def close(self):
        try:self.socket.shutdown(socket.SHUT_RDWR)
        except OSError:pass
        self.socket.close()


def connect_debugger(process,port,timeout=12):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if process.poll() is not None:raise RuntimeError('Chromium завершился до подключения менеджера. Код выхода: '+str(process.poll()))
        owner=listener_pid(port)
        if owner is not None:
            if owner!=process.pid:raise RuntimeError('Порт подключения занят другим процессом. Запуск остановлен.')
            connection=http.client.HTTPConnection('127.0.0.1',port,timeout=1)
            try:
                connection.request('GET','/json/version');response=connection.getresponse();body=response.read(65537)
                if response.status!=200 or len(body)>65536:raise OSError('Debugger metadata unavailable')
                endpoint=urlsplit(json.loads(body)['webSocketDebuggerUrl'])
                if endpoint.scheme!='ws' or endpoint.hostname!='127.0.0.1' or endpoint.port!=port or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment or not endpoint.path.startswith('/devtools/browser/'):
                    raise RuntimeError('Chromium вернул посторонний адрес подключения.')
                if listener_pid(port)!=process.pid:raise RuntimeError('Процесс подключения изменился. Запуск остановлен.')
                channel=DebugSocket(port,endpoint.path)
                if process.poll() is not None or listener_pid(port)!=process.pid:
                    channel.close();raise RuntimeError('Не удалось подтвердить владельца подключения Chromium.')
                return channel
            except (OSError,ValueError,KeyError):pass
            finally:connection.close()
        time.sleep(.05)
    raise RuntimeError('Chromium не открыл локальный канал подключения менеджера.')

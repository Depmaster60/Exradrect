import base64
import ctypes
import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
import socket
import struct
import threading
import unittest
from unittest.mock import Mock,patch
from exradrect.debug_socket import DebugSocket,connect_debugger,listener_pid
from exradrect.environment_runtime import SocketProtocol,launch_environment


def exact(connection,size):
    result=bytearray()
    while len(result)<size:
        data=connection.recv(size-len(result))
        if not data:raise OSError('Fixture closed')
        result.extend(data)
    return bytes(result)


def frame(payload,opcode=1,final=True):
    size=len(payload);data=bytes(((128 if final else 0)|opcode,size if size<126 else 126 if size<65536 else 127))
    if size>=126:data+=struct.pack('!H' if size<65536 else '!Q',size)
    return data+payload


class DebugFixture:
    def __init__(self):
        fixture=self;self.messages=[];self.masks=[];self.initial=False;self.number=0
        class Handler(BaseHTTPRequestHandler):
            protocol_version='HTTP/1.1'
            def log_message(self,*_):pass
            def do_GET(self):
                if self.path=='/json/version':
                    data=json.dumps({'webSocketDebuggerUrl':'ws://127.0.0.1:'+str(self.server.server_port)+'/devtools/browser/fixture'}).encode()
                    self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
                key=self.headers['Sec-WebSocket-Key']
                accept=base64.b64encode(hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
                self.send_response(101);self.send_header('Upgrade','websocket');self.send_header('Connection','Upgrade');self.send_header('Sec-WebSocket-Accept',accept);self.end_headers();self.wfile.flush()
                def send(value):self.connection.sendall(frame(json.dumps(value).encode()))
                try:
                    while True:
                        a,b=exact(self.connection,2);size=b&127
                        if size==126:size=struct.unpack('!H',exact(self.connection,2))[0]
                        elif size==127:size=struct.unpack('!Q',exact(self.connection,8))[0]
                        mask=exact(self.connection,4) if b&128 else bytes(4)
                        payload=exact(self.connection,size);payload=bytes(v^mask[i%4] for i,v in enumerate(payload))
                        fixture.masks.append(bool(b&128))
                        if a&15==10:continue
                        message=json.loads(payload);fixture.messages.append(message);method=message['method'];result={}
                        if method=='Browser.getVersion':result={'product':'Chrome/159.0.8153.0'}
                        if method=='Target.createTarget':fixture.number+=1;result={'targetId':'target'+str(fixture.number)}
                        if method=='Probe':
                            body=json.dumps({'id':message['id'],'result':{'value':'x'*70000}}).encode();cut=40
                            self.connection.sendall(frame(body[:cut],final=False)+frame(b'ping',9)+frame(body[cut:],0));continue
                        if method=='Disconnect':return
                        send({'id':message['id'],'result':result})
                        target=None
                        if method=='Target.setAutoAttach' and 'sessionId' not in message and not fixture.initial:
                            fixture.initial=True;target='initial'
                        if method=='Target.createTarget':target=result['targetId']
                        if target:send({'method':'Target.attachedToTarget','params':{'sessionId':target,'waitingForDebugger':True,'targetInfo':{'type':'page','targetId':target}}})
                        if method=='Browser.close':return
                except (OSError,ValueError):return
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.daemon_threads=True
        threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.05},daemon=True).start()

    @property
    def port(self):return self.server.server_port

    def close(self):self.server.shutdown();self.server.server_close()


@unittest.skipUnless(os.name=='nt','Windows debugger ownership boundary')
class DebugSocketTests(unittest.TestCase):
    def test_actual_loopback_owner_and_wrong_owner_rejected_before_http(self):
        fixture=DebugFixture()
        try:
            try:owner=listener_pid(fixture.port)
            except OSError as error:
                if error.errno==5:self.skipTest('Windows sandbox denies owner-table enumeration; runtime remains fail closed')
                raise
            self.assertEqual(owner,os.getpid())
            process=Mock(pid=os.getpid()+1000000);process.poll.return_value=None
            with self.assertRaisesRegex(RuntimeError,'другим процессом'):connect_debugger(process,fixture.port,.2)
            self.assertEqual(fixture.messages,[])
        finally:fixture.close()

    def test_websocket_masking_fragmented_reply_ping_and_disconnect(self):
        fixture=DebugFixture();protocol=None
        try:
            process=Mock(pid=os.getpid());process.poll.return_value=None
            with patch('exradrect.debug_socket.listener_pid',return_value=os.getpid()):
                protocol=SocketProtocol(connect_debugger(process,fixture.port))
            self.assertEqual(protocol.call('Probe')['value'],'x'*70000)
            with self.assertRaises(RuntimeError):protocol.call('Disconnect',timeout=2)
            self.assertTrue(all(fixture.masks))
        finally:
            if protocol:protocol.close()
            fixture.close()

    def test_normal_launch_uses_nonzero_owned_port_and_preserves_configuration_order(self):
        fixture=DebugFixture();controller=None
        process=Mock(pid=os.getpid());process.poll.return_value=None
        try:
            with patch('exradrect.debug_socket.choose_port',return_value=fixture.port),patch('exradrect.debug_socket.listener_pid',return_value=os.getpid()),patch('exradrect.environment_runtime.subprocess.Popen',return_value=process) as launch:
                controller=launch_environment('fixture.exe',['--user-data-dir=fixture'],['https://example.invalid/'],{'timezone':'Europe/London'},transport='loopback')
            args=launch.call_args.args[0]
            self.assertIn('--remote-debugging-port='+str(fixture.port),args)
            self.assertIn('--remote-debugging-address=127.0.0.1',args)
            self.assertFalse(any(a.startswith(('--remote-debugging-pipe','--remote-debugging-io-pipes','--enable-automation','--headless','--disable-blink-features','--remote-allow-origins')) for a in args))
            methods=[m['method'] for m in fixture.messages]
            self.assertLess(methods.index('Emulation.setTimezoneOverride'),methods.index('Page.navigate'))
            self.assertIn('Runtime.runIfWaitingForDebugger',methods)
        finally:
            if controller:controller.close()
            fixture.close()

    def test_owner_table_decoding_and_wildcard_listener_rejection(self):
        port=45678
        for address in ('127.0.0.1','0.0.0.0'):
            raw=struct.pack('=I',1)+struct.pack('=6I',2,struct.unpack('=I',socket.inet_aton(address))[0],socket.htons(port),0,0,1234)
            def table(buffer,size,*_):
                if buffer is None:size._obj.value=len(raw);return 122
                ctypes.memmove(buffer,raw,len(raw));return 0
            api=Mock();api.GetExtendedTcpTable.side_effect=table
            with patch('exradrect.debug_socket.ctypes.WinDLL',return_value=api):
                if address=='127.0.0.1':self.assertEqual(listener_pid(port),1234)
                else:
                    with self.assertRaises(OSError):listener_pid(port)

    def test_wrong_owner_never_receives_protocol_commands(self):
        fixture=DebugFixture();process=Mock(pid=os.getpid());process.poll.return_value=None
        try:
            with patch('exradrect.debug_socket.listener_pid',return_value=os.getpid()+1):
                with self.assertRaisesRegex(RuntimeError,'другим процессом'):connect_debugger(process,fixture.port)
            self.assertEqual(fixture.messages,[])
        finally:fixture.close()

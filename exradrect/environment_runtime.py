"""Profile configuration over a private pipe or owned loopback debugger socket."""
import base64
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time
from collections import deque
from .environment import commands

_PROTOCOL_WAKE=object()


def target_filter(include_page=False,workers=True):
    # waitForDebuggerOnStart must have a matching handler for worker targets too.
    # They need resuming even when their native APIs need no CDP emulation.
    kinds=(['page'] if include_page else [])+['iframe']+(['worker','shared_worker','service_worker'] if workers else [])
    return [{'type':kind} for kind in kinds]+[{'exclude':True}]


class ProtocolCommandError(RuntimeError):
    def __init__(self,method,code,message):
        self.method,self.code,self.detail=method,code,str(message)[:512]
        super().__init__('Chromium отклонил '+method+f' ({code}): '+self.detail)

    @property
    def session_gone(self):
        # A short-lived worker may terminate before its resume acknowledgement.
        # Only this explicit backend condition is harmless; configuration errors
        # and pipe disconnections still fail closed.
        return self.detail=='Session with given id not found.'


class ProtocolRequest:
    def __init__(self,number,method,history):
        self.number,self.method,self.history=number,method,history
        self.reply=queue.Queue()


class PipeProtocol:
    def __init__(self,read_fd,write_fd):
        self.read_fd,self.write_fd=read_fd,write_fd
        self.lock=threading.Lock(); self.pending={}; self.serial=0; self.closed=False
        self.events=queue.Queue()
        self.history=deque(maxlen=60)
        threading.Thread(target=self._read,daemon=True,name='environment-pipe').start()

    def _dispatch(self,message):
        if not isinstance(message,dict):raise ValueError('Invalid debugger message')
        if 'id' in message:
            with self.lock:waiter=self.pending.get(message['id'])
            if waiter:
                waiter.reply.put(message);self.events.put(_PROTOCOL_WAKE)
        else:self.events.put(message)

    def _disconnected(self):
        with self.lock:
            self.closed=True
            for waiter in self.pending.values():waiter.reply.put({'error':{'code':'disconnected'}})
        self.events.put(None)

    def _send_message(self,message):
        frame=json.dumps(message,separators=(',',':')).encode()+b'\0'
        while frame:
            written=os.write(self.write_fd,frame)
            if not written:raise OSError('Pipe closed')
            frame=frame[written:]

    def _read(self):
        buffer=bytearray()
        try:
            while True:
                data=os.read(self.read_fd,65536)
                if not data: break
                buffer.extend(data)
                if len(buffer)>8*1024*1024: raise ValueError('Protocol frame too large')
                while 0 in buffer:
                    frame,_,tail=buffer.partition(b'\0'); buffer=bytearray(tail)
                    if not frame: continue
                    message=json.loads(frame)
                    self._dispatch(message)
        except (OSError,ValueError): pass
        finally:
            self._disconnected()

    def begin_call(self,method,params=None,session=None,target_kind=None):
        with self.lock:
            if self.closed: raise RuntimeError('Соединение с Chromium закрыто перед '+method+'.')
            self.serial+=1; number=self.serial
            row={'method':method,'target_session':session is not None,'status':'pending'}
            if target_kind:row['target_type']=target_kind
            waiter=ProtocolRequest(number,method,row);self.pending[number]=waiter;self.history.append(row)
            message={'id':number,'method':method,'params':params or {}}
            if session: message['sessionId']=session
            try:
                self._send_message(message)
            except OSError:
                self.pending.pop(number,None)
                row['status']='write_error'
                raise RuntimeError('Не удалось передать настройки Chromium.') from None
        return waiter

    def _result(self,request,reply):
        with self.lock:self.pending.pop(request.number,None)
        if 'error' in reply:
            request.history['status']='error'
            if reply['error'].get('code')=='disconnected':raise RuntimeError('Chromium закрыл канал настроек до подтверждения '+request.method+'.')
            raise ProtocolCommandError(request.method,reply['error'].get('code'),reply['error'].get('message','No backend message'))
        request.history['status']='ack'
        return reply.get('result',{})

    def poll(self,request):
        try:reply=request.reply.get_nowait()
        except queue.Empty:return False,None
        return True,self._result(request,reply)

    def abandon(self,request,status='abandoned'):
        with self.lock:self.pending.pop(request.number,None)
        if request.history['status']=='pending':request.history['status']=status

    def call(self,method,params=None,session=None,timeout=10):
        request=self.begin_call(method,params,session)
        try:
            return self._result(request,request.reply.get(timeout=timeout))
        except queue.Empty:
            self.abandon(request,'timeout')
            raise RuntimeError('Chromium не подтвердил команду '+method+'.') from None
        finally:
            with self.lock:self.pending.pop(request.number,None)

    def close(self):
        with self.lock:
            if self.write_fd is None: return
            fd=self.write_fd; self.write_fd=None; self.closed=True
        os.close(fd)
        # On Windows a synchronous pipe read must be cancelled before closing.
        try:
            import ctypes,msvcrt
            kernel=ctypes.WinDLL('kernel32',use_last_error=True)
            kernel.CancelIoEx.argtypes=[ctypes.c_void_p,ctypes.c_void_p]
            kernel.CancelIoEx(msvcrt.get_osfhandle(self.read_fd),None)
        except (OSError,ImportError): pass
        try: os.close(self.read_fd)
        except OSError: pass


class SocketProtocol(PipeProtocol):
    def __init__(self,connection):
        self.connection=connection
        super().__init__(None,None)

    def _send_message(self,message):self.connection.send(json.dumps(message,separators=(',',':')).encode())

    def _read(self):
        try:
            while True:self._dispatch(json.loads(self.connection.receive()))
        except (OSError,ValueError):pass
        finally:self._disconnected()

    def close(self):
        with self.lock:self.closed=True
        self.connection.close()


class EnvironmentBrowser:
    def __init__(self,process,protocol,environment,native_fields=(),observe_workers=True):
        self.process,self.protocol,self.environment=process,protocol,environment
        self.native_fields=set(native_fields)
        self.observe_workers=observe_workers;self.initialized=False;self.target_errors={}
        self.error=None; self.ready=threading.Event(); self.sessions={}
        self.ua_params=None
        self.session_condition=threading.Condition()
        self.target_events=deque(maxlen=80)
        threading.Thread(target=self._events,daemon=True,name='environment-targets').start()

    def _events(self):
        # One outstanding configuration command per session, but never block
        # event dispatch on its reply. A worker can require another target to
        # be resumed before acknowledging its own startup.
        jobs={};completed=set()
        def discard(job):
            request=job.get('request')
            if request:self.protocol.abandon(request)
            jobs.pop(job['session'],None)
            with self.session_condition:
                target_id=job['target'].get('targetId')
                if self.sessions.get(target_id)==job['session']:self.sessions.pop(target_id,None)
                self.session_condition.notify_all()
        def failed(job,error):
            discard(job)
            if isinstance(error,ProtocolCommandError) and error.session_gone:return False
            if not self.observe_workers and self.initialized:
                # A rejected new tab must not close every already configured
                # window. Close only the unconfigured target and report it.
                target=job['target']['targetId'];self.target_errors[target]=str(error)
                if len(self.target_errors)>64:self.target_errors.pop(next(iter(self.target_errors)))
                with self.session_condition:self.session_condition.notify_all()
                try:self.protocol.call('Target.closeTarget',{'targetId':target},timeout=2)
                except RuntimeError:pass
                return False
            self.error=job['target'].get('type','target')+': '+str(error);self.ready.set()
            with self.session_condition:self.session_condition.notify_all()
            for other in list(jobs.values()):discard(other)
            try:self.protocol.call('Browser.close',timeout=2)
            except RuntimeError:pass
            return True
        def advance(job):
            if not job['commands']:
                session=job['session'];target=job['target'];jobs.pop(session,None);completed.add(session)
                if target.get('type') in ('page','iframe'):
                    with self.session_condition:
                        self.sessions[target['targetId']]=session;self.session_condition.notify_all()
                if target.get('type')=='page':self.ready.set()
                return
            method,values=job['commands'].popleft()
            job['request']=self.protocol.begin_call(method,values,job['session'],target_kind=job['target'].get('type'))
            job['deadline']=time.monotonic()+10
        while True:
            try:event=self.protocol.events.get(timeout=.05)
            except queue.Empty:event=_PROTOCOL_WAKE
            if event is None:return
            if isinstance(event,dict) and event.get('method')=='Target.detachedFromTarget':
                detached=event.get('params',{}).get('sessionId')
                completed.discard(detached)
                if detached in jobs:discard(jobs[detached])
                with self.session_condition:
                    for target_id,session_id in list(self.sessions.items()):
                        if session_id==detached:self.sessions.pop(target_id,None)
                    self.session_condition.notify_all()
            if isinstance(event,dict) and event.get('method')=='Target.attachedToTarget':
                params=event['params'];session=params['sessionId'];target=params['targetInfo']
                self.target_events.append({'event':'attached','type':target.get('type'),'waiting_for_debugger':params.get('waitingForDebugger',True)})
                if session in jobs or session in completed:continue
                plan=[]
                kind=target.get('type')
                if kind in ('page','iframe','worker','shared_worker','service_worker'):
                    if self.ua_params:plan.append(('Emulation.setUserAgentOverride',self.ua_params))
                    for method,values in commands(self.environment):
                        if method=='Emulation.setHardwareConcurrencyOverride' and 'cpu' in self.native_fields:continue
                        if kind in ('worker','shared_worker','service_worker') and method!='Emulation.setHardwareConcurrencyOverride':continue
                        if kind=='iframe' and method in ('Emulation.setDeviceMetricsOverride','Emulation.setGeolocationOverride'):continue
                        plan.append((method,values))
                if kind in ('page','iframe'):
                    plan.append(('Target.setAutoAttach',{'autoAttach':True,'waitForDebuggerOnStart':True,'flatten':True,'filter':target_filter(workers=self.observe_workers)}))
                if params.get('waitingForDebugger',True):plan.append(('Runtime.runIfWaitingForDebugger',{}))
                job={'session':session,'target':target,'commands':deque(plan),'request':None};jobs[session]=job
                try:advance(job)
                except RuntimeError as error:
                    if failed(job,error):return
            for job in list(jobs.values()):
                if not job.get('request'):continue
                try:
                    ready,_=self.protocol.poll(job['request'])
                    if ready:
                        job['request']=None;advance(job)
                    elif time.monotonic()>=job['deadline']:
                        method=job['request'].method;self.protocol.abandon(job['request'],'timeout');job['request']=None
                        raise RuntimeError('Chromium не подтвердил команду '+method+'.')
                except RuntimeError as error:
                    if failed(job,error):return

    def initialize(self,pages):
        info=self.protocol.call('Browser.getVersion')
        permission='denied' if self.environment.get('geolocation_mode')=='blocked' else {'ask':'prompt','allow':'granted'}.get(self.environment.get('geolocation_permission'))
        if permission:self.protocol.call('Browser.setPermission',{'permission':{'name':'geolocation'},'setting':permission})
        from .fingerprint_model import ua_override
        requested_ua=ua_override(self.environment,info)  # Also validates the core major version.
        self.ua_params=None if 'identity' in self.native_fields else requested_ua
        self.protocol.call('Target.setAutoAttach',{'autoAttach':True,'waitForDebuggerOnStart':True,
            'flatten':True,'filter':target_filter(include_page=True,workers=self.observe_workers)})
        if not self.ready.wait(12): raise RuntimeError('Не удалось применить настройки к первой вкладке.')
        if self.error: raise RuntimeError(self.error)
        # Initial about:blank is the only page until the first configuration ack.
        for url in pages: self.open_url(url)
        self.initialized=True

    def open_page(self,url):
        """Return the exact newly configured target, without guessing from session order."""
        if self.error: raise RuntimeError(self.error)
        result=self.protocol.call('Target.createTarget',{'url':'about:blank'})
        target=result['targetId'];deadline=time.monotonic()+12
        with self.session_condition:
            while target not in self.sessions:
                remaining=deadline-time.monotonic()
                if self.error:raise RuntimeError(self.error)
                if target in self.target_errors:raise RuntimeError('Не удалось настроить новую вкладку: '+self.target_errors[target])
                if remaining<=0:raise RuntimeError('Новая вкладка не подтвердила применение отпечатка.')
                self.session_condition.wait(remaining)
            session=self.sessions[target]
        result=self.protocol.call('Page.navigate',{'url':url},session)
        if result.get('errorText'):raise RuntimeError('Chromium не открыл страницу: '+result['errorText'])
        return {'targetId':target,'sessionId':session,'navigation':result}

    def open_url(self,url):
        return self.open_page(url)['navigation']

    def check_url(self):
        expected=dict(self.environment)
        if expected.get('gpu'):
            from .native_persona import GPU_PRESETS
            expected['_gpu_info']=GPU_PRESETS[expected['gpu']]
        fragment=base64.urlsafe_b64encode(json.dumps(expected).encode()).decode().rstrip('=')
        return (Path(__file__).parent/'web'/'fingerprint.html').resolve().as_uri()+'#'+fragment

    def close(self):
        self.protocol.close()


def launch_environment(browser,args,pages,environment,extra_args=(),stderr=None,transport='pipe'):
    if transport=='loopback':return launch_loopback_environment(browser,args,pages,environment,extra_args,stderr)
    if transport!='pipe':raise ValueError('Неизвестный транспорт подключения менеджера.')
    if os.name!='nt': raise RuntimeError('Экспериментальный режим пока поддерживает только Windows.')
    import msvcrt
    child_read,parent_write=os.pipe()
    parent_read,child_write=os.pipe()
    protocol=None; process=None;controller=None
    try:
        handles=[msvcrt.get_osfhandle(child_read),msvcrt.get_osfhandle(child_write)]
        for handle in handles: os.set_handle_inheritable(handle,True)
        startup=subprocess.STARTUPINFO(); startup.lpAttributeList={'handle_list':handles}
        switches=['--remote-debugging-pipe','--remote-debugging-io-pipes='+','.join(str(h & 0xffffffff) for h in handles)]
        process=subprocess.Popen([browser,*args,*switches,*extra_args,'about:blank'],
            startupinfo=startup,close_fds=True,stdout=subprocess.DEVNULL,stderr=stderr if stderr is not None else subprocess.DEVNULL)
        os.close(child_read); child_read=None; os.close(child_write); child_write=None
        protocol=PipeProtocol(parent_read,parent_write)
        native_fields=set()
        if any(arg.startswith('--exradrect-platform=') for arg in args):native_fields.add('identity')
        if any(arg.startswith('--exradrect-hardware-concurrency=') for arg in args):native_fields.add('cpu')
        controller=EnvironmentBrowser(process,protocol,environment,native_fields)
        controller.initialize(pages)
        return controller
    except Exception:
        configuration_error=controller.error if controller is not None else None
        exit_code=process.poll() if process is not None else None
        if process is not None and exit_code is None:
            try: exit_code=process.wait(timeout=0.2)
            except subprocess.TimeoutExpired: pass
        if process is not None and process.poll() is None:
            try:
                if protocol: protocol.call('Browser.close',timeout=2)
                process.wait(timeout=3)
            except (RuntimeError,subprocess.TimeoutExpired):
                process.terminate(); process.wait(timeout=5)
        if protocol: protocol.close()
        else:
            os.close(parent_read); os.close(parent_write)
        if configuration_error:raise RuntimeError('Не удалось настроить Chromium: '+configuration_error) from None
        if exit_code is not None and exit_code!=0:
            raise RuntimeError('Chromium завершился до применения настроек. Код выхода: '+str(exit_code)+'.') from None
        raise
    finally:
        for fd in (child_read,child_write):
            if fd is not None: os.close(fd)


def launch_loopback_environment(browser,args,pages,environment,extra_args=(),stderr=None):
    from .debug_socket import choose_port,connect_debugger
    if os.name!='nt':raise RuntimeError('Режим профилей пока поддерживает только Windows.')
    port=choose_port();process=None;protocol=None;controller=None
    try:
        switches=['--remote-debugging-address=127.0.0.1','--remote-debugging-port='+str(port)]
        process=subprocess.Popen([browser,*args,*switches,*extra_args,'about:blank'],close_fds=True,
            stdout=subprocess.DEVNULL,stderr=stderr if stderr is not None else subprocess.DEVNULL)
        protocol=SocketProtocol(connect_debugger(process,port))
        native_fields=set()
        if any(arg.startswith('--exradrect-platform=') for arg in args):native_fields.add('identity')
        if any(arg.startswith('--exradrect-hardware-concurrency=') for arg in args):native_fields.add('cpu')
        controller=EnvironmentBrowser(process,protocol,environment,native_fields,observe_workers=False)
        controller.initialize(pages);return controller
    except Exception:
        if process is not None and process.poll() is None:
            try:
                if protocol:protocol.call('Browser.close',timeout=2)
                process.wait(timeout=3)
            except (RuntimeError,subprocess.TimeoutExpired):process.terminate();process.wait(timeout=5)
        if protocol:protocol.close()
        raise

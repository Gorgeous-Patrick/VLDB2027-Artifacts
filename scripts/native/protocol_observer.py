"""Passive socket-send to ReadyForQuery timing; no SQL or transport changes."""
from contextvars import ContextVar
from functools import wraps
from time import perf_counter_ns
import hashlib
import itertools

ACTIVE=ContextVar('db_protocol_capture',default=None)
SEQUENCE=itertools.count()

class SocketProbe:
    def __init__(self, sock): self.sock=sock
    def __getattr__(self,name): return getattr(self.sock,name)
    def sendall(self,data,*args,**kwargs):
        state=ACTIVE.get()
        if state is not None and state['send_ns'] is None and data[:1] in (b'P',b'Q'):
            state['send_ns']=perf_counter_ns()
            state['sent_bytes']=len(data)
        return self.sock.sendall(data,*args,**kwargs)

def install():
    import continuation_probe as sink
    from jaclang.data.pgwire import PgWireConnection as C
    old_connect=C._connect_socket
    @wraps(old_connect)
    def connect(self,*a,**kw):
        result=old_connect(self,*a,**kw)
        assert not isinstance(self._sock,SocketProbe)
        self._sock=SocketProbe(self._sock)
        return result
    C._connect_socket=connect
    old_read=C._read_message
    @wraps(old_read)
    def read(self,*a,**kw):
        kind,payload=old_read(self,*a,**kw)
        state=ACTIVE.get()
        if kind=='Z' and state is not None and state['send_ns'] is not None:
            assert state['ready_ns'] is None
            state['ready_ns']=perf_counter_ns()
        return kind,payload
    C._read_message=read
    def wrap(original,batch):
        @wraps(original)
        def call(self,statements,*a,**kw):
            assert ACTIVE.get() is None,'Unexpected nested wire API'
            sqls=[s[0] for s in statements] if batch else [statements]
            state=dict(sequence=next(SEQUENCE),connection=id(self),send_ns=None,ready_ns=None,
                sent_bytes=0,statement_count=len(sqls),sqls=sqls,batch=batch,status='started')
            token=ACTIVE.set(state)
            try:
                result=original(self,statements,*a,**kw);state['status']='returned';return result
            except BaseException as error:
                state['status']='raised';state['error_type']=type(error).__name__;raise
            finally:
                ACTIVE.reset(token)
                metadata=sink.CONNECTIONS.get(id(self))
                state['backend_pid']=metadata[0] if metadata else None
                sink.event('db_protocol_exchange',**state)
        return call
    C.run=wrap(C.run,False)
    C.run_batch=wrap(C.run_batch,True)

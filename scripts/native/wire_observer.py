"""Live-branch API/message observation, not an old DIRECT runtime overlay.

Single run wall is API entry->return, NOT send->Ready wall. Actual inbound
C/E/Z frames provide completion/error/Ready counts. Batch send->Ready timing
comes only from the driver's existing event seam. No socket sends or waits added.
"""
import atexit,copy,json,os,struct,sys,sysconfig,threading,time
from pathlib import Path


def gil():
    assert sysconfig.get_config_var('Py_GIL_DISABLED')==1 and not sys._is_gil_enabled()
    return dict(gil_enabled=False,Py_GIL_DISABLED=1)

def install():
    import continuation_probe as sink
    from jaclang.data import pgwire
    directory=Path(os.environ['TTG_PERF_DIR']);directory.mkdir(exist_ok=True)
    lock=threading.RLock();tls=threading.local();connections={};calls=[];batches=[];errors=[]
    prefix=f"live-wire-{os.environ['TTG_PERF_SERVER_GENERATION']}-{os.getpid()}"
    def identity():return dict(**sink._identity(sink.binding()),thread_id=threading.get_ident())
    old_read=pgwire.PgWireConnection._read_message
    def read(connection):
        kind,payload=old_read(connection)
        if kind=='K':
            backend,_=struct.unpack('!II',payload);connections[id(connection)]=(backend,str(connection.database),str(connection.application_name));sink.connected(connection,backend)
        state=getattr(tls,'current',None)
        if state is not None and state['connection']==id(connection):
            if kind=='C':state['command_complete']+=1
            if kind=='E':state['error_messages']+=1
            if kind=='I':state['empty_messages']+=1
            if kind=='Z':state['ready_messages']+=1;state['actual_ready_ns']=time.perf_counter_ns()
        return kind,payload
    pgwire.PgWireConnection._read_message=read
    old_run=pgwire.PgWireConnection.run
    def run(connection,sql,**params):
        previous=getattr(tls,'current',None);state=dict(**identity(),connection=id(connection),sql=sql,parameter_names=sorted(params),parameter_count=len(params),api_start_ns=time.perf_counter_ns(),command_complete=0,error_messages=0,empty_messages=0,ready_messages=0,actual_ready_ns=None,GIL=gil(),status='started')
        tls.current=state
        try:
            result=old_run(connection,sql,**params);state['status']='returned';state['returned_rows']=len(result);return result
        except BaseException as e:state['status']='raised';state['error_type']=type(e).__name__;raise
        finally:
            state['api_end_ns']=time.perf_counter_ns();state['api_wall_ns']=state['api_end_ns']-state['api_start_ns'];state['backend_pid'],state['database'],state['application_name']=connections.get(id(connection),(None,None,None))
            tls.current=previous
            with lock:calls.append(state)
    pgwire.PgWireConnection.run=run
    old_event=pgwire.pgwire_batch_event
    def event(value):
        result=old_event(value)
        try:
            record=dict(event=copy.deepcopy(value),identity=identity(),GIL=gil());record['backend_pid'],record['database'],record['application_name']=connections.get(value['connection_id'],(None,None,None))
            with lock:batches.append(record)
        except Exception as e:
            with lock:errors.append(dict(phase=value.get('phase'),error=type(e).__name__+': '+str(e)))
        return result
    pgwire.pgwire_batch_event=event
    fn=pgwire.PgWireConnection.run_batch
    if fn.__globals__.get('pgwire_batch_event')is old_event:fn.__globals__['pgwire_batch_event']=event
    assert fn.__globals__.get('pgwire_batch_event')is event,'Detached batch callback was not installed'
    old_flush=sink.flush
    def flush():
        result=old_flush()
        with lock:cc=calls[:];bb=batches[:];ee=errors[:];calls.clear();batches.clear();errors.clear()
        for suffix,rows in [('api',cc),('batch',bb),('errors',ee)]:
            if rows:
                with(directory/(prefix+'.'+suffix+'.jsonl')).open('a')as f:
                    for r in rows:f.write(json.dumps(r,separators=(',',':'))+'\n')
        result['live_wire']=dict(api=len(cc),batch_events=len(bb),errors=len(ee));return result
    sink.flush=flush;atexit.register(flush)
    (directory/(prefix+'.startup.json')).write_text(json.dumps(dict(pid=os.getpid(),GIL=gil(),scope='Live branch; single-run API wall is not send-to-Ready interval. Actual C/E/Z counts; batch timing from actual seam.'))+'\n')
    return flush


def install_probability_projection():
    import compact_observer
    old=compact_observer.project_state
    def project(state,capture=None):
        result=old(state,capture);background=state.fusion.get('background_sql')
        if isinstance(background,dict):
            scalar={k:v for k,v in background.items()if type(v)is int}
            probability=background.get('probability')
            if probability is not None:
                assert type(probability)is dict and all(type(k)is str and type(v)is int for k,v in probability.items())
                scalar['probability']=dict(probability)
            result['fusion']['background_sql']=scalar
        artifacts=[]
        if capture is not None:
            for graph,candidates in capture.graphs.values():
                background_plan=graph.access_plan.get('background_sql',{})
                for name,program in background_plan.get('programs',{}).items():
                    prefix=getattr(graph,'_model_prefix',None)
                    encoded=json.dumps(prefix,sort_keys=True,separators=(',',':'))
                    import hashlib
                    artifacts.append(dict(walker=str(graph.walker_name),program=str(name),model_prefix=prefix,
                        model_prefix_sha256=hashlib.sha256(encoded.encode()).hexdigest(),
                        demands=[dict(id=d['id'],recurrence=bool(d.get('recurrence')),linear=bool(d.get('linear')),linear_profiled=bool(d.get('linear_profiled')))for d in program.get('demands',[])],
                        fusion_pairs=len(program.get('fusion_pairs',[]))))
        result['benchmark_compiled_artifacts']=artifacts
        return result
    compact_observer.project_state=project

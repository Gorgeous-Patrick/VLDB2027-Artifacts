"""GB measurement client, derived from accepted client_v2 + execution/client.

Only response evidence retention and caller-bound timeouts differ. Full business
bytes remain in response-body files; parsed envelopes are returned unchanged to
the business oracle and are NOT retained in self.requests. HTTP timer still ends
immediately after the complete body read, before hashing/write/parse/drain.
This is bounded across requests, not a streaming body/parser implementation.
Lineage and exact differences: measurement-client-lineage.json.
"""
import hashlib,json,math,os,time,urllib.error,urllib.request
from pathlib import Path

class DrainFailure(RuntimeError):pass

class Client:
    def __init__(self,directory,port,control,*,request_timeout=300,setup_timeout=1800,drain_timeout=60):
        self.directory=Path(directory);self.port=port;self.control=control;self.token=None
        self.generation=0;self.phase='setup';self.requests=[];self.reset=False
        for value in (request_timeout,setup_timeout,drain_timeout):
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0:
                raise ValueError('Timeout must be a positive finite number')
        self.request_timeout=request_timeout;self.setup_timeout=setup_timeout;self.drain_timeout=drain_timeout
    def post(self,path,body,token=None,phase=None,regime=None):
        # Same normalization and finally-persistence as execution/client.py.
        before=len(self.requests);regime=regime or phase or self.phase
        wire_phase='workflow' if regime in ('cold','training','evaluation','workflow') else regime
        try:
            return self._post(path,body,token,wire_phase)
        finally:
            if len(self.requests)>before:self.requests[-1]['regime']=regime
            (self.directory/'requests.json').write_text(json.dumps(self.requests,indent=2)+'\n')
    def _post(self,path,body,token=None,phase=None):
        phase=phase or self.phase;rid=f'{self.generation}:{len(self.requests)}'
        headers={'Content-Type':'application/json','X-TTG-Perf-Request':rid}
        token=self.token if token is None else token
        if token:headers['Authorization']='Bearer '+token
        if phase=='workflow' and self.reset:
            headers['X-TTG-Perf-Reset-Profile']='1';self.reset=False
        req=urllib.request.Request(f'http://127.0.0.1:{self.port}'+path,data=json.dumps(body).encode(),headers=headers)
        wall=time.time();start=time.perf_counter_ns()
        try:
            with urllib.request.urlopen(req,timeout=self.request_timeout if phase=='workflow' else self.setup_timeout)as response:raw=response.read();status=response.status
        except urllib.error.HTTPError as error:raw=error.read();status=error.code
        except (TimeoutError,urllib.error.URLError,ConnectionError,OSError)as error:
            observed=time.perf_counter_ns()
            timeout=isinstance(error,TimeoutError)or isinstance(getattr(error,'reason',None),TimeoutError)
            row=dict(request=rid,phase=phase,path=path,input=body if path.startswith('/walker/')else'<private auth omitted>',
                output=None,http_status=None,start_ns=start,end_ns=None,http_e2e_ms=None,response_completed=False,
                censored=True,timeout=timeout,observation_end_ns=observed,elapsed_until_failure_ms=(observed-start)/1e6,
                wall_start=wall,wall_observed_end=time.time(),server_generation=self.generation,error=type(error).__name__+': '+str(error))
            self.requests.append(row)
            with(self.directory/'http-raw.jsonl').open('a')as f:f.write(json.dumps(row)+'\n')
            if timeout:raise TimeoutError('Business/setup HTTP timeout; censored receipt saved')from error
            raise
        end=time.perf_counter_ns();wall_end=time.time();walker=path.startswith('/walker/')
        body_ref=None
        if walker:
            body_path=self.directory/f'response-body-{rid.replace(":","-")}.bin'
            with body_path.open('xb') as stream:
                stream.write(raw);stream.flush();os.fsync(stream.fileno())
            body_ref=dict(path=str(body_path),sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
        row=dict(request=rid,phase=phase,path=path,input=body if walker else '<private auth omitted>',
            output=None if walker else'<private auth omitted>',http_status=status,start_ns=start,end_ns=end,
            http_e2e_ms=(end-start)/1e6,wall_start=wall,wall_end=wall_end,server_generation=self.generation,
            response_completed=True,censored=False,raw_response=body_ref if walker else'<private auth omitted>',
            parse_status='not_attempted',drain_status='not_attempted')
        self.requests.append(row)
        with(self.directory/'http-receipts.jsonl').open('a')as f:f.write(json.dumps(dict(stage='response_received_before_parse_and_drain',**row))+'\n')
        try:
            try:envelope=json.loads(raw);row['parse_status']='passed'
            except Exception as error:
                row.update(parse_status='failed',error=type(error).__name__+': '+str(error));raise RuntimeError('HTTP JSON parse failed; full response retained')from error
            row['output']=dict(storage='lossless_raw_response_reference',**body_ref) if walker else'<private auth omitted>'
            # No response contents in metadata, even on later drain failure.
            # The independent oracle receives the same full parsed envelope.
            drain_start=time.perf_counter_ns();row.update(drain_start_ns=drain_start,drain_status='started')
            req=urllib.request.Request(f'http://127.0.0.1:{self.control}/drain',data=b'',headers={'X-TTG-Perf-Drain-Request':rid})
            try:
                with urllib.request.urlopen(req,timeout=self.drain_timeout)as response:drained=json.loads(response.read())
                row.update(post_response_drain=drained,drain_end_ns=time.perf_counter_ns())
                assert drained.get('pending')==0,'Post-HTTP background drain incomplete'
                row['drain_status']='passed'
            except Exception as error:
                row.update(drain_status='failed',drain_end_ns=time.perf_counter_ns(),failure_stage='post_response_drain',drain_error=type(error).__name__+': '+str(error))
                raise DrainFailure('Post-response drain failed; completed HTTP retained, infrastructure failure')from error
        finally:
            with(self.directory/'http-raw.jsonl').open('a')as f:f.write(json.dumps(row)+'\n')
        assert 200<=status<300 and envelope.get('ok')is not False and not envelope.get('error'),f'HTTP/native failure at {path}: {status}'
        return envelope
    def walker(self,name,body=None,token=None,target=None,phase=None):
        return self.post('/walker/'+name+('/'+str(target)if target else ''),body or {},token,phase)
    @staticmethod
    def one_report(envelope):
        data=envelope.get('data',envelope)
        assert not data.get('diagnostics') and not data.get('error'),'Native diagnostic/error'
        reports=data['reports'];assert len(reports)==1,'Exactly one business report required'
        return reports[0]

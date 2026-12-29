"""JS/Sequelize cell driver sharing the native fixture and verification protocol.

No database action occurs on import. The parent controller owns the dedicated
remote instance, source binding, rotated schedule and resource/deadline guard.
"""
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.error
import urllib.request
from uuid import UUID

import jac_side

HERE = Path(__file__).resolve().parent


def _write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')


def _free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def _get_json(port, path, timeout=60):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=timeout) as response:
        assert response.status == 200
        return json.loads(response.read())


class JSProcess:
    def __init__(self, sample, *, app_directory, workload, actor, jwt_secret, expected_token,
                 database_url, children, node='node', environment=None,
                 server_source=None, startup_timeout=300, request_timeout=300,
                 control_timeout=60):
        self.sample = Path(sample)
        self.port = _free_port()
        self.node = node
        self.children = children
        self.server_source = Path(server_source or HERE / 'js/server.js').resolve()
        self.environment = dict(os.environ, **(environment or {}), DATABASE_URL=database_url)
        self.startup_timeout = startup_timeout
        self.request_timeout = request_timeout
        self.control_timeout = control_timeout
        self.process = None
        self.log = None
        self.requests = []
        self.config = dict(app_directory=str(Path(app_directory).resolve()), workload=workload,
                           actor=str(UUID(actor)), jwt_secret=jwt_secret,
                           expected_token=expected_token, port=self.port)

    def start(self, check=None):
        assert self.process is None
        private = self.sample / 'private'
        private.mkdir(mode=0o700)
        config_path = private / 'js-config.json'
        fd = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(self.config, stream)
        self.environment['VW_SERVICE_CONFIG'] = str(config_path)
        self.log = (self.sample / 'js-server.log').open('x')
        if check is not None: check()
        argv = [self.node, str(self.server_source)]
        self.process = subprocess.Popen(argv, env=self.environment,
            stdout=self.log, stderr=subprocess.STDOUT, cwd=self.config['app_directory'])
        self.children.append(self.process)
        _write(self.sample / 'js-process.json', dict(pid=self.process.pid, argv=argv,
            started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            app_directory=self.config['app_directory'], server_source=jac_side.ref(self.server_source),
            port=self.port, credentials_omitted=True))
        deadline = time.monotonic() + self.startup_timeout
        while time.monotonic() < deadline:
            if check is not None: check()
            if self.process.poll() is not None:
                raise RuntimeError('JS server exited before readiness; log preserved')
            try:
                value = _get_json(self.port, '/ready', timeout=1)
                assert value['ready'] and value['pid'] == self.process.pid
                _write(self.sample / 'js-ready.json', value)
                return
            except (OSError, urllib.error.URLError):
                time.sleep(.1)
        raise TimeoutError('JS server startup exceeded declared timeout')

    def metrics(self):
        return _get_json(self.port, '/metrics', self.control_timeout)

    def request(self, body, token, *, phase, operation_id):
        rid = 'js:' + str(len(self.requests))
        data = json.dumps(body).encode()
        request = urllib.request.Request(f'http://127.0.0.1:{self.port}/workflow',
            data=data, headers={'Content-Type': 'application/json', 'X-Request-ID': rid,
                                'Authorization': 'Bearer ' + token})
        row = dict(request_id=rid, phase=phase, operation_id=operation_id, input=body,
                   response_completed=False, business_oracle_passed=False)
        wall_start = time.time(); start = time.perf_counter_ns()
        try:
            try:
                with urllib.request.urlopen(request, timeout=self.request_timeout) as response:
                    raw = response.read(); status = response.status
            except urllib.error.HTTPError as error:
                raw = error.read(); status = error.code
            end = time.perf_counter_ns()
            row.update(start_ns=start, end_ns=end, http_ms=(end-start)/1e6,
                       wall_start=wall_start, wall_end=time.time(), status=status,
                       response_completed=True)
            body_path = self.sample / ('js-response-' + rid.replace(':', '-') + '.bin')
            body_path.write_bytes(raw)
            row['raw_response'] = dict(jac_side.ref(body_path), bytes=len(raw))
            # The completed-body timer stops before all parsing/control/oracle work.
            envelope = json.loads(raw)
            control_start = time.perf_counter_ns()
            metrics = self.metrics()
            control_end = time.perf_counter_ns()
            assert metrics['pending'] == 0 and metrics['background_jobs'] == 0
            observed = [r for r in metrics['records'] if r['request'] == rid]
            assert len(observed) == 1
            observed = observed[0]
            assert observed['pending_queries'] == 0
            row.update(server_record=observed,
                post_response_drain=dict(pending=0, observed_pool_futures=0, background_jobs=0,
                    control_ms=(control_end-control_start)/1e6,
                    scope='Post-response observation only; JS awaited all business promises before response.'),
                post_response_drain_wall_ms=(control_end-control_start)/1e6,
                sql_driver_calls=len(observed['queries']),
                sql_command_results=sum(len(q.get('results', [])) for q in observed['queries']),
                ready_for_query_messages=observed['ready_for_query'],
                database_received_bytes=observed['database_received_bytes'])
            assert status == 200 and observed['passed'] and not envelope.get('error')
            assert all(q.get('error') is None and q.get('elapsed_ms') is not None
                       for q in observed['queries'])
            return envelope, row
        except BaseException as error:
            row.update(error=type(error).__name__ + ': ' + str(error),
                       elapsed_until_failure_ms=(time.perf_counter_ns()-start)/1e6)
            raise
        finally:
            self.requests.append(row)
            with (self.sample / 'js-http-receipts.jsonl').open('a') as stream:
                stream.write(json.dumps(row) + '\n')
            _write(self.sample / 'js-requests.json', self.requests)

    def stop(self):
        if self.process is None: return
        process = self.process
        if process.poll() is None:
            process.terminate()
        code = process.wait(timeout=90)
        self.log.close(); self.process = None
        _write(self.sample / 'js-stopped.json', dict(pid=process.pid, exit_code=code,
            finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            sequelize_close_acknowledged=code == 0))
        assert code == 0, 'JS shutdown failed; preserve all evidence'

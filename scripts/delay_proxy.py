#!/usr/bin/env python3
"""Bounded TCP stream-delay relay; Python 3.11+, no privileges required.

Each direction schedules each received chunk at monotonic receive time + RTT/2.
Deadlines overlap: this is neither a sleep per serial chunk nor a direction-flip
heuristic. Run the identical relay with --rtt-ms 0 for the control.

This emulates stream delivery delay, not kernel packet latency: TCP handshakes,
ACKs, congestion control and segmentation are not delayed. Receive timestamps
are userspace observations; queue backpressure can defer those observations.
OS scheduling and send backpressure can add lateness, reported in the stats.
The byte bound covers application data queued/in flight per direction; kernel
socket buffers are separate. SelectSelector supplies sub-ms timeouts but has
the platform select() descriptor limit (typically 1024 on Linux).
No application payload, SQL, credentials, or exception messages are recorded.
"""

import argparse
import asyncio
from collections import deque
import ipaddress
import json
import math
import os
from pathlib import Path
import selectors
import signal
import socket
import tempfile
import time


def direction_stats():
    return dict(bytes_received=0, bytes_sent=0, chunks_received=0, chunks_sent=0,
                outstanding_bytes=0, peak_outstanding_bytes=0,
                deadline_waits=0, hold_seconds_sum=0.0,
                hold_seconds_min=None, hold_seconds_max=0.0,
                release_lateness_seconds_sum=0.0,
                release_lateness_seconds_max=0.0, eof_received=False,
                eof_sent=False)


def error_codes(exc):
    """Retain failure types/errno without exception text that might carry data."""
    if isinstance(exc, BaseExceptionGroup):
        return [item for child in exc.exceptions for item in error_codes(child)]
    return [{"type": type(exc).__name__, "errno": getattr(exc, "errno", None)}]


class DelayProxy:
    def __init__(self, *, target_host, target_port, rtt_ms, stats_path,
                 listen_host="127.0.0.1", listen_port=0,
                 max_queued_bytes=1024 * 1024, chunk_bytes=65536,
                 max_connections=128):
        if not math.isfinite(rtt_ms) or rtt_ms < 0:
            raise ValueError("rtt_ms must be finite and nonnegative")
        if min(max_queued_bytes, chunk_bytes, max_connections) <= 0:
            raise ValueError("buffer sizes and connection limit must be positive")
        if not 0 <= listen_port <= 65535 or not 1 <= target_port <= 65535:
            raise ValueError("invalid port")
        listen_host = "127.0.0.1" if listen_host == "localhost" else listen_host
        if not ipaddress.ip_address(listen_host).is_loopback:
            raise ValueError("listen address must be a loopback IP or localhost")
        self.target_host, self.target_port = target_host, target_port
        self.listen_host, self.listen_port = listen_host, listen_port
        self.rtt_ms, self.delay = rtt_ms, rtt_ms / 2000
        self.max_queued_bytes, self.chunk_bytes = max_queued_bytes, chunk_bytes
        self.max_connections = max_connections
        self.stats_path = Path(stats_path)
        self.connections = []
        self.handlers = set()
        self.listener = self.accept_task = None
        self.status = "created"
        self.started_unix = time.time()
        self.rejected_connections = 0
        self.errors = []

    async def start(self):
        self.loop = asyncio.get_running_loop()
        addresses = await self.loop.getaddrinfo(
            self.target_host, self.target_port, type=socket.SOCK_STREAM)
        self.target_addresses = addresses
        family = socket.AF_INET6 if ":" in self.listen_host else socket.AF_INET
        self.listener = socket.socket(family, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.setblocking(False)
        self.listener.bind((self.listen_host, self.listen_port))
        self.listener.listen(128)
        self.address = self.listener.getsockname()
        self.status = "running"
        self.write_stats()
        self.accept_task = asyncio.create_task(self._accept(), name="proxy-accept")

    async def _accept(self):
        while True:
            client, peer = await self.loop.sock_accept(self.listener)
            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if len(self.handlers) >= self.max_connections:
                self.rejected_connections += 1
                client.close()
                continue
            record = dict(id=len(self.connections) + 1, client_peer=peer,
                          client_sockname=client.getsockname(),
                          server_sockname=None, backend_peer=None,
                          opened_unix=time.time(), closed_unix=None,
                          status="connecting", errors=[],
                          client_to_server=direction_stats(),
                          server_to_client=direction_stats())
            self.connections.append(record)
            task = asyncio.create_task(self._connection(client, record),
                                       name=f"proxy-connection-{record['id']}")
            self.handlers.add(task)
            task.add_done_callback(self.handlers.discard)

    async def _connection(self, client, record):
        backend = None
        try:
            failures = []
            for family, socktype, proto, _, address in self.target_addresses:
                backend = socket.socket(family, socktype, proto)
                backend.setblocking(False)
                backend.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                try:
                    await self.loop.sock_connect(backend, address)
                    break
                except OSError as exc:
                    failures.append(exc)
                    backend.close()
                    backend = None
            if backend is None:
                raise ExceptionGroup("backend connection failed", failures)
            record.update(server_sockname=backend.getsockname(),
                          backend_peer=backend.getpeername(), status="active")
            async with asyncio.TaskGroup() as group:
                group.create_task(self._direction(client, backend,
                                  record["client_to_server"]))
                group.create_task(self._direction(backend, client,
                                  record["server_to_client"]))
            record["status"] = "closed"
        except asyncio.CancelledError:
            record["status"] = "shutdown"
            raise
        except Exception as exc:
            record["status"] = "failed"
            record["errors"] = error_codes(exc)
        finally:
            client.close()
            if backend is not None:
                backend.close()
            record["closed_unix"] = time.time()

    async def _direction(self, source, destination, stats):
        pending = deque()
        changed = asyncio.Condition()
        outstanding = 0

        async def receive():
            nonlocal outstanding
            while True:
                async with changed:
                    await changed.wait_for(lambda: outstanding < self.max_queued_bytes)
                    available = self.max_queued_bytes - outstanding
                data = await self.loop.sock_recv(source, min(self.chunk_bytes, available))
                received_at = self.loop.time()
                async with changed:
                    pending.append((received_at, data))
                    outstanding += len(data)
                    stats["outstanding_bytes"] = outstanding
                    stats["peak_outstanding_bytes"] = max(
                        stats["peak_outstanding_bytes"], outstanding)
                    stats["bytes_received"] += len(data)
                    if data:
                        stats["chunks_received"] += 1
                    else:
                        stats["eof_received"] = True
                    changed.notify_all()
                if not data:
                    return

        async def send():
            nonlocal outstanding
            while True:
                async with changed:
                    await changed.wait_for(lambda: bool(pending))
                    received_at, data = pending.popleft()
                deadline = received_at + self.delay
                remaining = deadline - self.loop.time()
                if remaining > 0:
                    stats["deadline_waits"] += 1
                    await asyncio.sleep(remaining)
                released_at = self.loop.time()
                if not data:
                    destination.shutdown(socket.SHUT_WR)
                    stats["eof_sent"] = True
                    return
                hold = released_at - received_at
                stats["hold_seconds_sum"] += hold
                stats["hold_seconds_min"] = (hold if stats["hold_seconds_min"] is None
                                               else min(stats["hold_seconds_min"], hold))
                stats["hold_seconds_max"] = max(stats["hold_seconds_max"], hold)
                lateness = max(0.0, released_at - deadline)
                stats["release_lateness_seconds_sum"] += lateness
                stats["release_lateness_seconds_max"] = max(
                    stats["release_lateness_seconds_max"], lateness)
                await self.loop.sock_sendall(destination, data)
                stats["bytes_sent"] += len(data)
                stats["chunks_sent"] += 1
                async with changed:
                    outstanding -= len(data)
                    stats["outstanding_bytes"] = outstanding
                    changed.notify_all()

        try:
            async with asyncio.TaskGroup() as group:
                group.create_task(receive())
                group.create_task(send())
        finally:
            stats["outstanding_bytes"] = 0

    def snapshot(self):
        statuses = [item["status"] for item in self.connections]
        return dict(schema_version=1, status=self.status,
                    started_unix=self.started_unix, updated_unix=time.time(),
                    requested_added_rtt_ms=self.rtt_ms,
                    one_way_delay_ms=self.rtt_ms / 2,
                    delay_model="per-receive-chunk overlapping monotonic deadlines",
                    selector=type(self.loop._selector).__name__,
                    listen_address=getattr(self, "address", None),
                    target_host=self.target_host, target_port=self.target_port,
                    max_queued_bytes_per_direction=self.max_queued_bytes,
                    chunk_bytes=self.chunk_bytes, max_connections=self.max_connections,
                    total_connections=len(statuses),
                    active_connections=sum(s in ("connecting", "active") for s in statuses),
                    failed_connections=statuses.count("failed"),
                    closed_connections=statuses.count("closed"),
                    shutdown_connections=statuses.count("shutdown"),
                    rejected_connections=self.rejected_connections,
                    total_bytes_received=sum(c[d]["bytes_received"] for c in self.connections
                                             for d in ("client_to_server", "server_to_client")),
                    total_bytes_sent=sum(c[d]["bytes_sent"] for c in self.connections
                                         for d in ("client_to_server", "server_to_client")),
                    errors=self.errors, connections=self.connections)

    def write_stats(self):
        self.stats_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=self.stats_path.name + ".",
                                         dir=self.stats_path.parent)
        try:
            with os.fdopen(fd, "w") as output:
                json.dump(self.snapshot(), output, indent=2, allow_nan=False)
                output.write("\n")
            os.replace(temporary, self.stats_path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    async def close(self):
        if self.accept_task is not None:
            self.accept_task.cancel()
            result = await asyncio.gather(self.accept_task, return_exceptions=True)
            for exc in result:
                if isinstance(exc, Exception):
                    self.errors.extend(error_codes(exc))
        if self.listener is not None:
            self.listener.close()
        handlers = list(self.handlers)
        for task in handlers:
            task.cancel()
        await asyncio.gather(*handlers, return_exceptions=True)
        self.handlers.clear()
        self.status = "stopped"
        self.write_stats()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--listen-host", default="127.0.0.1")
    parser.add_argument("--listen-port", type=int, required=True)
    parser.add_argument("--target-host", required=True)
    parser.add_argument("--target-port", type=int, default=5432)
    parser.add_argument("--rtt-ms", "--delay-ms", dest="rtt_ms", type=float, required=True,
                        help="total added round-trip milliseconds (each direction gets half)")
    parser.add_argument("--stats-path", type=Path, required=True)
    parser.add_argument("--max-queued-bytes", type=int, default=1024 * 1024)
    parser.add_argument("--chunk-bytes", type=int, default=65536)
    parser.add_argument("--max-connections", type=int, default=128)
    parser.add_argument("--stats-interval", type=float, default=1)
    args = parser.parse_args(argv)
    if not math.isfinite(args.stats_interval) or args.stats_interval <= 0:
        parser.error("stats interval must be finite and positive")
    try:
        DelayProxy(**{k: v for k, v in vars(args).items() if k != "stats_interval"})
    except ValueError as exc:
        parser.error(str(exc))
    return args


async def serve(args):
    proxy = DelayProxy(**{k: v for k, v in vars(args).items() if k != "stats_interval"})
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop.set)
    periodic = stopper = None
    try:
        await proxy.start()

        async def update():
            while True:
                await asyncio.sleep(args.stats_interval)
                proxy.write_stats()

        periodic = asyncio.create_task(update(), name="proxy-stats")
        stopper = asyncio.create_task(stop.wait(), name="proxy-stop")
        done, _ = await asyncio.wait((periodic, stopper, proxy.accept_task),
                                     return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            await task
    finally:
        for task in (periodic, stopper):
            if task is not None:
                task.cancel()
        await asyncio.gather(*(t for t in (periodic, stopper) if t is not None),
                             return_exceptions=True)
        await proxy.close()
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.remove_signal_handler(signum)


def main():
    args = parse_args()
    with asyncio.Runner(loop_factory=lambda: asyncio.SelectorEventLoop(
            selectors.SelectSelector())) as runner:
        runner.run(serve(args))


if __name__ == "__main__":
    main()

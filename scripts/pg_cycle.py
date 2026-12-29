"""One pg_ctl cycle on the database host. Supplied to python3 on stdin via SSH."""

from pathlib import Path
import json
import os
import subprocess
import sys
import time


def check(data, port):
    marker = data / "VISITWEAVE_DEDICATED"
    assert data.is_absolute() and data == data.resolve(strict=True)
    assert data.stat().st_uid == os.geteuid() != 0
    assert not marker.is_symlink() and marker.stat().st_uid == os.geteuid()
    assert marker.read_text().strip() == f"allow exclusive restart on {port}"
    fields = (data / "postmaster.pid").read_text().splitlines()
    assert fields[1] == str(data) and fields[3] == port
    assert fields[7].strip() == "ready"
    return int(fields[0])


def main():
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    data, exe, port, child, level, label = sys.argv[1:]
    data = Path(data)
    assert level in ("0", "-1") and Path(exe).is_absolute()
    assert label.isalnum() and len(label) == 24
    old = check(data, port)
    # PostgreSQL publishes the PID file and SQL start timestamps separately.
    # Verify the live parent of the checkpointer reported by this exact TCP endpoint.
    assert child.isdigit()
    (parent,) = [
        int(line.split()[1])
        for line in Path("/proc", child, "status").read_text().splitlines()
        if line.startswith("PPid:")
    ]
    assert parent == old, "PostgreSQL belongs to a different data directory"
    ctl = [exe, "-D", str(data), "-w", "-t", "90"]
    os.umask(0o077)
    log = data.parent / ("visitweave-" + label + ".log")
    with log.open("xb"):
        pass
    subprocess.run(ctl + ["-m", "fast", "stop"], check=True, stdout=subprocess.DEVNULL)
    assert not (data / "postmaster.pid").exists()
    subprocess.run(
        ctl
        + [
            "-l",
            str(log),
            "-o",
            "-c log_min_duration_statement="
            + level
            + " -c log_line_prefix='VW|%m|%p|%d|' -c lc_messages=C -c log_destination=stderr -c logging_collector=off -c log_statement=none -c log_parameter_max_length=0",
            "start",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    started = (data / "postmaster.pid").read_text().splitlines()[2]
    new = check(data, port)
    assert old != new
    print(
        json.dumps(
            dict(
                old_pid=old,
                new_pid=new,
                epoch=started,
                log=log.name,
                log_min_duration_statement=int(level),
                wall=time.time(),
            )
        )
    )


if __name__ == "__main__":
    main()

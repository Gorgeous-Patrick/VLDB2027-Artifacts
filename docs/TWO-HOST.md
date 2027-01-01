# Live experiments on two hosts

Use a dedicated PostgreSQL host and a separate application host on a trusted
private network. All commands after database setup run at the repository
root on the application host. The HTTP client, Jac, prefetch workers, JS
baselines, observers and optional delay relay run there. Only PostgreSQL
runs on the other host. SSH runs a short control script on that host before
each restart. SQL traffic uses the private TCP address, without SSH tunneling.

## 1. Database administrator

Use PostgreSQL 18.6 with UTF-8 and an unmodified template0. Start with a
dedicated instance. The examples use documentation addresses 192.0.2.10
(application) and 192.0.2.20 (database). Substitute the actual private IPv4
addresses throughout. Jac's bundled driver uses plaintext TCP with password
authentication. Use an isolated trusted network or a private network tunnel.
Keep this instance off the public Internet.

Use a Linux cluster owned and started with pg_ctl by the SSH account.
It must have a private writable parent directory, its own port, Python 3,
and a readable /proc in the PostgreSQL PID namespace. No service manager
should auto-restart this instance. Put persistent startup settings in
postgresql.conf. Keep logging_collector off and use stderr for the session
duration logs. The primary and sensitivity runners restart this instance.
Never point the controller at a shared cluster.

As a PostgreSQL administrator, run the following once. Use a unique random
password made of letters, digits and the characters `._~-`. Use a role
owned by this experiment only.

```sh
createuser --no-superuser --no-createrole --createdb --pwprompt vwreview
psql -d postgres -c 'GRANT pg_read_all_stats TO vwreview'
psql -d postgres -c 'SHOW config_file' -c 'SHOW hba_file'
```

The read-only statistics role lets the launcher identify the checkpointer
and check for other client connections. CREATEDB alone leaves backend
types hidden. Only grant this on the dedicated experiment instance.

Set the following in postgresql.conf on the dedicated instance.

```ini
listen_addresses = '192.0.2.20'
port = 5432
password_encryption = 'scram-sha-256'
```

Allow this one application address in pg_hba.conf. Check the order of
rules and restrict the host firewall to that address.

```text
host all vwreview 192.0.2.10/32 scram-sha-256
```

On the database host, as the cluster owner, start or restart the instance
after editing its configuration. The following assumes the instance has been stopped after role setup.
Adjust both paths and the port to match the cluster.

```sh
export PGDATA=/srv/visitweave/data
export PG_CTL=/usr/lib/postgresql/18/bin/pg_ctl
umask 077
printf 'allow exclusive restart on 5432\n' > "$PGDATA/VISITWEAVE_DEDICATED"
"$PG_CTL" -D "$PGDATA" -l "$PGDATA/../initial.log" -w start
```

Verify noninteractive access from the application host with
`ssh -o BatchMode=yes pgowner@192.0.2.20 'python3 --version'`.
The control script checks the marker, owner, canonical directory, port and
the parent PID of the checkpointer reported by the TCP endpoint. It refuses
to proceed when another client is connected. Reserve exclusive access for
the entire run. The script leaves PostgreSQL available for the next cell.
Duration logs remain private on the database host next to PGDATA.
The role needs CONNECT on postgres and must own the databases it creates. Keep other
sessions off the prepared databases while copying. No extensions are needed.
Allow about 124 decimal GB for 19 primary populations and another 64 GB for
the nine extra populations, plus a working copy, WAL, temp files and free
space. A 250 GB or larger volume is advisable for the full set. Quick runs
use much less space. Check free space and WAL retention before a full build.

## 2. Application host

Tested on Linux x86-64 with Python 3.12, free-threaded CPython 3.14.6,
Node.js 18.20.8 and npm 10. Use the free-threaded executable for the Jac venv.
The ordinary Python interpreter runs the controller. Only paper rendering and the full driver need the plotting environment.

```sh
unset PYTHONPATH JAC_DB_URL JAC_ACCESS_POLICY JAC_BIND_LOGIN_ROOT VW_DIAG_BOUND_LOGIN
export XDG_CACHE_HOME="$PWD/.build/cache"
python3.14t -I -m venv --without-pip .venv-ft
.venv-ft/bin/python -I -B scripts/install.py
.venv-ft/bin/python -I -B scripts/runtime.py --mode adaptive-wait
npm ci --prefix baselines --ignore-scripts
node scripts/check_apps.js
python3 -B scripts/verify.py
cp experiment.example.toml experiment.toml
```

Edit experiment.toml on the application host. Set both the TCP and SSH endpoints.
If the venv is elsewhere, set VW_PYTHON to its absolute Python executable.
The launcher checks the Jac module path and requires a free-threaded interpreter.

```toml
host = "192.0.2.20"
port = 5432
user = "vwreview"

[cluster]
ssh = "pgowner@192.0.2.20"
pgdata = "/srv/visitweave/data"
pg_ctl = "/usr/lib/postgresql/18/bin/pg_ctl"
```

Put one matching record in the application user's ~/.pgpass. Substitute
the password. Use a literal asterisk for the database field because the
launcher makes new database names. The reader accepts this exact format.

```text
192.0.2.20:5432:*:vwreview:REPLACE_WITH_THE_PRIVATE_PASSWORD
```

```sh
chmod 600 ~/.pgpass
python3 -B run.py prepare --app daytrader
python3 -B run.py quick --app daytrader --metric both --output out/first
python3 -B scripts/check_receipts.py out/first
python3 -B run.py plot out/first
```

PGPASSFILE selects a different private file. A pre-set PGPASSWORD takes
precedence. Never put credentials in the repository or command arguments.
The launcher rejects loopback settings and equal client and server addresses.
It prints the connected endpoints. Keep run directories private because
they include addresses, trial names, diagnostics and request metadata.

## 3. Choose what to run

| Command | Data | Processes per mode | Cold / warmup / evaluation workflows |
|---|---|---:|---|
| prepare | quick by default, optional --scale paper | 0 | Builds or verifies |
| quick | two extra copies of the selected component | 1 | 1 / 1 / 2 |
| main | primary populations | 3 | 1 / 2 / 8 |
| supplemental | recorded populations by default, optional --scale quick | 3 | 1 / 2 / 3 |

`prepare` is optional. If a named database already exists, the launcher
checks the graph, indexes and view names. It never overwrites that database.
Use fresh databases with the supplied view definitions. Every run clones a
verified database using CREATE DATABASE ... TEMPLATE. The runner deletes only
its own randomly named working database after checking its owner and OID.
The two RW workloads use their respective parent images. Do not share a
prepared database with a different role or run two controllers concurrently.

```sh
python3 -B scripts/database.py list
python3 -B run.py quick --app jdrive jdrive_rw --modes off base adaptive assume_one
python3 -B run.py prepare --app jdrive --scale paper
python3 -B run.py main --app jdrive --metric protocol --output out/jdrive
python3 -B run.py plot out/jdrive
python3 -B run.py supplemental --app jdrive --study rtt --output out/jdrive-rtt
python3 -B run.py plot out/jdrive-rtt
```

Use `--all` in place of `--app ...` to run all applicable workloads.
The [README](../README.md) gives the complete commands. Each output path
must be new. Omitting --output creates a timestamped directory under out/.
The launcher processes jobs sequentially, rotating mode order by repeat.
Allow hours for full campaigns. The full runtime of this launcher has not
been measured. The timeout is one hour per application process, four hours
per image validation or build and 30 minutes for cloning or retirement.
Failure stops the run. Inspect worker.log and the last directory without a
matching processes.csv row. Retry with a new output directory and select
the affected app and modes. If the controller was killed, check the trial
receipt, OID and backend activity before retiring any leftover trial copy.
No automatic removal of existing databases occurs on the next launch.

* Protocol modes are sequelize, reformulator, dbridge, off, base, adaptive
  and assume_one. The Jac selectors include the [recorded runtime hooks](PROVENANCE.md).
  The baseline programs are the shipped versions, including the DBridge reproduction.
* Main defaults to all five campaigns. Quick and supplemental default
  to protocol. Use --metric both for just protocol and HTTP. Use --metric
  http for Jac alone. Each measurement uses a new business process.
* Supplemental covers JDrive, OpenMRS and OpenFGA with six modes, omitting Base.
  With no --study it runs the three population settings (db525, main, db950),
  three request sizes (request) and three delays (rtt). The relay runs even
  at zero added delay. Before and after each process, the probe warms five
  times then times 25 SELECT 1 requests on a persistent connection. The
  client's protocol observer checks the actual peer, including worker sockets.
  Each new process learns at its own setting. At paper scale the 6.5 GB
  reference uses the first three evaluations of each primary process from
  `--primary out/main`. JDrive and OpenFGA DBridge reuse Sequelize after
  comparing the complete source directories. See reuse.jsonl for the exact
  process, file digest and workflow indices. Use all six arms together.
  Only fresh points are needed when selecting --study rtt alone.
  The quick-scale schedule runs each requested arm independently.

## January 1 retest coverage

After the two-host setup above, use new output directories for the following
commands. They select the [January retest](../evidence/2027-01-01-visit-limit/README.md)
cells with the regular image checks. The campaigns below combine the original
invocations by workload and keep HTTP and protocol in separate processes.
These commands perform real measurements. For the archived figures alone,
use [offline replay](../README.md#1-inspect-and-reproduce-the-results-offline).

```sh
python3 -B run.py main --app openfga_check openfga_rw typo3_menu contao_navigation \
    --modes adaptive assume_one --metric both --output out/retest/conditional
python3 -B run.py main --app erpnext_cost_rollup atlas_lineage \
    --modes base adaptive assume_one --metric both --output out/retest/other
python3 -B run.py supplemental --app openfga_check --scale paper \
    --modes adaptive assume_one --metric protocol \
    --primary out/retest/conditional --output out/retest/sensitivity
```

Expect 48 and 36 primary processes, then 48 new sensitivity processes plus
six primary references. This two-arm selection includes neither DBridge nor
its Sequelize source. Use the full schedule below for all comparisons.

## Full run

The complete driver performs the following stages in order. Use the ordinary
plotting venv on the application host and a separate free-threaded Jac venv.
Reserve a new directory for each run. Keep the config and PostgreSQL password
outside that directory.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt
.venv/bin/python -B scripts/full.py --output out/round
```

The corresponding individual commands, for use instead of the driver, are

```sh
python3 -B run.py main --all --output out/main
python3 -B run.py plot out/main
python3 -B run.py supplemental --all --primary out/main --output out/sensitivity
python3 -B run.py plot out/sensitivity
.venv/bin/python -B scripts/live_figures.py out/main out/figures --supplemental out/sensitivity
```

Omit --supplemental from the last command to render the primary results alone.
The renderer requires complete paper-scale inputs. Partial and quick campaigns
use run.py plot and their diagnostic CSV files. The live pipeline reads frozen
programs, workload metadata, generator recipes and validation contracts.
It never substitutes archived observations for unmeasured points.

| Primary campaign | Selector | Independent cells | Output |
|---|---|---:|---|
| Client protocol time, durations and exchanges | protocol | 21 × 7 × 3 = 441 | processes.csv with metric protocol |
| HTTP workflow latency | http | 21 × 4 × 3 = 252 | processes.csv with metric http |
| Logical reads and dynamic groups | counts | 21 × 2 = 42 | graph-counts/graph-counts.csv |
| Access-count prediction accuracy | prediction | 5 × 3 = 15 | prediction.csv |
| Prefetch usage | utilization | 21 × 4 × 3 = 252 | usage.csv and usage-eval-workflows.csv |

To exercise every campaign on one small database, run

```sh
python3 -B run.py quick --app contao_navigation --metric all --output out/check
python3 -B scripts/check_receipts.py out/check
python3 -B run.py plot out/check
```

The quick command schedules 18 cells for a prediction workload and 17 for
other workloads. The counts campaign executes exactly one complete demand
workflow in each of Off and Base with no warmup. The graph projection
requires matching invocation and source sequences, or matching menu demand
sites and ordered origins. Each Access retains its group IDs in
graph-counts/assignments.jsonl.gz. An uncovered site must be an audited
singleton. One block may form one region. Backend launches do not define
these counts.

Prediction runs use Adaptive on OpenMRS, OpenFGA, Keycloak, TYPO3 and Contao.
Each learned prediction must precede native entry. Compare its squared error
with constant one on the same labels. Preserve missing, cold and censored
observations with reasons. Utilization runs use all four Jac modes with
separate relationship and payload units. Sum counts over evaluation workflows
per process. For prefetched P, demanded D, matched intersection I and actual
use U, accuracy = I/P, coverage = I/D, effective utilization = U/D, unused =
P − U. Figure 7 plots U/P. Undefined or incomplete ratios stay empty.
Scalar-only projections are recorded separately when present. Diagnostics
keep the raw ledgers and per-process reductions in compressed files and
never contribute observations to either latency campaign.

At paper scale the supplementary matrix contains 3 applications × 9 settings
× 6 arms × 3 repeats. The controller records 384 new processes, 54 references
to primary evaluations and 48 additional references to identical Sequelize
programs. There are 486 timing entries in total. Keep both directories
together to preserve the relative paths in reuse.jsonl.

## Measurement boundaries

The driver samples Query or Parse send through the matching ReadyForQuery.
The Jac socket observer covers all threads. The JS observer wraps pg.
Each workflow's protocol_ms is the union of foreground and background
intervals. Exchanges count all completed intervals, including overlapping
ones. They are not SQL statement counts. The background column counts
exchanges on Jac SQL worker threads. Raw timestamps are only comparable
within a process. Setup, probes, resets and independent checks are outside
measurement. Each workflow compares ordered business reports to the
registered oracle. RW checks include the committed change and reset. After
each process a separate connection compares the selected graph with its
seed, ignoring version counters and update timestamps.

### Native service lifecycle

1. Restore a private test account for the selected graph root in the
   disposable database using Jac identity storage. The public graph
   contains no reusable passwords. No new business root is created.
2. Start the original native CLI in Off mode. Issue POST /user/login.
   Verify that the signed login root matches the selected actor. Check
   the selected graph and stop this preverification process.
3. Restart PostgreSQL with pg_ctl and retain the OS page cache. The protocol
   run sets log_min_duration_statement to 0 and HTTP uses -1. No SQL probe
   runs between that restart and business server startup. The application
   host starts a fresh process with the selected configuration.
4. For Jac, send the Bearer token through the native HTTP stack to
   /walker/name or /walker/name/target. The original client starts its timer
   before opening the request and stops it after reading the entire body.
   Hashing, parsing, comparison and /drain follow the response timer.
   Authentication of the request stays inside the timer. Issuing the token
   occurs outside. Sum the business request times within each workflow.
   The read-only root transaction overlay and the RW path retain their
   original boundaries. Each RW workflow resets through VolumeReset before
   the timed read-write-read request. Check committed state independently.
5. The three JS baselines also receive a token from Jac. The original Node
   server verifies the JWT and selected token on /workflow. It awaits the
   Sequelize transaction before responding. The client checks /metrics
   for pending work. Only the protocol campaign measures these baselines.
6. Stop the business service, start a separate Off verification process
   and check persisted state. Reset RW state outside measurement. Use
   a fresh database copy for the separate HTTP campaign. The original
   observers run in both campaigns. Only the protocol campaign contributes
   wire times and only the HTTP campaign contributes E2E results.

The [source manifest](../scripts/native/sources.json) identifies the reused
files and excerpts. Deployment changes include generating test credentials,
cloning rebuilt databases, checking graph rows from Node and passing paths
through the two-host config. Keep the server log directory private. It may
contain SQL values. The launcher retains these logs on the database host
and retrieves only per-statement fingerprints, status and timing components
via SSH after the business process and log interval close. PostgreSQL uses
a per-backend prefix and C messages. The receiver checks database, PID,
statement order, normalized SQL and status. It matches reset operations on
pooled connections before excluding them. Server time sums parse, bind and
execute durations or a simple statement duration. Missing execution time
leaves the exact sum empty. Session startup Ready messages stay outside the
exchange count. Multiple statements may share a Ready boundary. Unknown SQL
shapes stay explicit in the unknown column. The launcher omits the original
lab pilot watchdog and cold-storage archive transfer.

## Inspect a result

* plan.json identifies the studies, processes, selected modes and phases.
  Database receipts include measured size, row counts and actor IDs.
* Each timing directory contains worker.log and rows.jsonl with individual phases.
  Each protocol event contains start ns, end ns and a background flag.
  Native login and service evidence is in http-raw.jsonl, native-proof.json
  or js-proof.json, and post-proof.json. Response files are relative to the
  cell. cluster.jsonl and restart.jsonl link the database PIDs and log files.
  RTT runs include proxy.json and before.json/after.json.
* processes.csv contains one mean per process or declared reference, excluding cold and
  warmup workflows. complete.json appears only after all checks and cleanup.
  The plot command reads processes.csv directly and generates SVGs for
  available protocol, exchange, server and HTTP metrics. Each chart shows
  the mean and range of process means for each app, study, point, metric
  and mode. Diagnostic-only runs verify their CSVs.
* Use scripts/replay.py for the archived paper figures. Use scripts/live_figures.py
  for the new measurement set. Neither writes to evidence/.

## Scope of the two-host validation

The following checks used the native HTTP path with PostgreSQL 18.6 on a
second Linux host, SCRAM, a dedicated cluster, real restarts and the quick
population. Each measured arm ran one fresh process with four workflows.
Counts are exchanges per evaluation workflow.

| Workload | Protocol arms and counts | Independent Jac HTTP runs |
|---|---|---|
| DayTrader | Sequelize 103, Reformulator 4, DBridge 3, Off 103, Base 4, Adaptive 4, Assume One 4 | All four modes |
| JDrive RW | Sequelize 296, Base 17 | Base |
| JDrive, 0/1/3 ms added RTT | Adaptive 5 at each setting | None |
| Assembly BOM | Reformulator 633, Adaptive 12 | Adaptive |
| OpenMRS | Reformulator 777, Adaptive 15 | Adaptive |
| TYPO3 | Adaptive 43 | Adaptive |

The first four primary-workload rows with protocol measurements (DayTrader,
JDrive RW, Assembly BOM and OpenMRS) matched all 24 archived evaluation
counts per arm. TYPO3 used a non-superuser role with CREATEDB and
pg_read_all_stats. Its count falls within the archived range of 43 to 44.
The [validation summary](native-smoke.json) includes 25 fresh business
processes and 180 verified business responses across the six workloads.

One intermediate smoke run stopped before an HTTP cell because PostgreSQL
reported different seconds in its PID file and SQL start timestamp. The
controller now checks the live checkpointer parent PID instead. No incomplete
run is used as a completed campaign. These checks verify selected inputs and
protocol counts. They establish neither full-scale latency equivalence nor
coverage of every application. Run `python3 -B scripts/test_trial.py` for
offline checks of source identities, controller behavior and inputs.

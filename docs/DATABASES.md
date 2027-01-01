# Rebuild the PostgreSQL graphs

Run commands from the checkout root. The generator needs Python 3.12 with
assertions enabled, Node.js 18.20.8 and the pinned PostgreSQL driver. It
generates the application graph from the workload fixtures. You do not need
Jac, a private database dump, a lab account or the original application server
to build it.

## Choose a workflow

```sh
python3 -B scripts/database.py list
python3 -B scripts/database.py plan jdrive --scale paper
python3 -B scripts/database.py check
```

These commands are offline. The first maps 21 workloads to 19 databases.
The second prints the expected population and target name without allocating
the database. The third checks all 28 build recipes against the recorded seed
and copy inputs. It does not inspect a live server.

| Scale | Selected data | Extra components | Intended use |
|---|---|---|---|
| `quick` (default) | Complete request graph | Two | Test the import, copy logic and correctness |
| `paper` | Same graph as quick | Exact recorded batches | Rebuild the study population |

For JDrive, the paper graph has 15,644 actors with 255 folders each.
Expect 3,989,220 business nodes, 3,989,220 edges and 15,648 roots, for
7,994,088 rows in `anchors`. The quick database has 1,537 rows. Both issue
requests against the same actor. A larger database does not imply a larger
request.

## Build one database

Use a dedicated PostgreSQL 18.6 server with UTF-8, an empty template0, and
a login role with CREATEDB and permission to connect to the maintenance
database `postgres`. The role owns the new database. For example, a local
PostgreSQL administrator can run `createuser --createdb --pwprompt vwreview`
once. Configure the password through a private PostgreSQL password file
covering both `postgres` and the generated databases. Use mode 0600 on Unix.
For a remote server use your configured host, port and secure connection
settings. The scripts never start or restart that server.

```sh
npm ci --prefix baselines --ignore-scripts
export PGHOST=192.0.2.20 PGPORT=5432 PGUSER=vwreview
python3 -B scripts/database.py build jdrive
python3 -B scripts/database.py verify jdrive
```

The first database is `vw_jdrive_quick`. A build always runs verification.
A later `verify` opens the specified database and uses session-local helpers
and a read-only snapshot to check the stored graph. On success the command
returns zero and prints JSON with the database name, actor IDs, counts and
size. The last two size fields are in bytes. Progress goes to stderr.

For the full JDrive population run the following commands with the same
connection settings.

```sh
python3 -B scripts/database.py build jdrive --scale paper
python3 -B scripts/database.py verify jdrive --scale paper
python3 -B scripts/database.py bindings jdrive > jdrive-bindings.json
```

The output database is `vw_jdrive_paper`. The bindings file maps the actor
and application keys to graph identifiers. They stay fixed across scales.
Use these references to address the selected objects. No login secrets or
precomputed query answers are required. To run the application against a disposable copy,
follow the [two-host guide](TWO-HOST.md) and use the same IPv4 address,
port and role in experiment.toml. Substitute the real database address for
the documentation address above. The lower-level builder reads PGHOST,
PGPORT and PGUSER. The launcher supplies them automatically.

```sh
python3 -B run.py quick --app jdrive
```

## Select the study

| Option | Database | Workloads |
|---|---|---|
| `--study main` (default) | Primary population, also the 6.5 GB reference and RTT data | All primary workloads, three for RTT |
| `--study db525` | 5.25 GB target, same request as main | JDrive, OpenMRS, OpenFGA |
| `--study db950` | 9.5 GB target, same request as main | Same three |
| `--study request` | Separate 6.5 GB target, three selected actors in one database | Same three |

Use the same study and scale on build and verify. All sizes are decimal
targets for the paper scale. The request study uses 256, 1,024 and 4,096
folders for JDrive or 63, 255 and 1,023 heap entries for OpenMRS and OpenFGA.
These are candidate sizes. The workload may stop early. The request study
has its own generator and physical order, even where a size resembles main.
Only its smallest selected component is replicated as background data.

```sh
python3 -B scripts/database.py plan openmrs_concept_set --study request --scale paper
python3 -B scripts/database.py build openmrs_concept_set --study request --scale paper
python3 -B scripts/database.py bindings openmrs_concept_set --study request
```

Build `jdrive` and `openfga_check` once. The aliases `jdrive_rw` and
`openfga_rw` resolve to those same databases. Preserve a pristine master
for each. For write trials, use an isolated working copy, for example
`createdb --template=vw_jdrive_paper vw_jdrive_trial` while no other session
is connected to the template. A business reset may leave different versions
or timestamps. Verify the pristine image before a run.

ERPNext uses `vw_erpnext_cost_rollup_typed_quick` and
`vw_erpnext_cost_rollup_typed_paper`. The launcher leaves earlier images
without the `_typed` suffix untouched. Those images could store a fixture
value such as `2.0` as `2`. PostgreSQL considers the two JSONB numbers
equal, but the Jac prefetch validator distinguishes their decoded types.
The builder retains the fixture's numeric representation through the Node
transport and compares JSONB text for the seed and reference copies. Only
the archived seed and layout checksum calculation uses the historical
normalization of integral floats.

Building all primary databases requires about 123.5 GB of stored data.
The nine additional databases account for another 63.8 GB. Budget extra
space for WAL, temporary files, working copies and backups. It is fine to
build one at a time. No command drops, overwrites or resumes a database.
After an interruption, inspect the partial database and choose a fresh
cluster or have the owner rename it before retrying. An existing name
causes an error before any population step.

## What matches the recorded build

1. [Fixture code](../scripts/fixtures.py) and the [request generators](../datasets/request_scale.py)
   construct fields and edges. The [layout records](../datasets/layouts/)
   preserve synthetic graph UUIDs in import order, timestamps, type fingerprints,
   copy namespaces and batch ends. No identity accounts are exported.
2. [Seed reconstruction](../scripts/graph_seed.py) checks the SHA-256 of
   the ordered anchor rows against the native snapshot. The second digest
   covers the namespace, batch ends and original component including the
   [typed remapping paths](../datasets/clone_layout.py). Both digests use
   sorted JSON keys, ASCII escapes and compact separators. The primary count
   reference is [workloads.csv](../evidence/workloads.csv).
   The other populations use the build's exact structural row count and
   [recorded size](../evidence/supplemental/aggregate.csv) for Off, which
   used the reference build. The verifier checks the actual sizes of
   rebuilt OpenFGA databases separately against the [image records](../evidence/audit/images.csv).
3. [Schema](../datasets/schema.sql) follows Jac's store, identity and
   document DDL. PostgreSQL [generates IDs](../datasets/expand.sql) and
   [inserts copies](../datasets/copies.sql) in the recorded order. Only typed
   references change, including Atlas GUID fields. A batch commits before
   the next one starts. The loader also installs the ordinary SQL views
   distributed with the JS baselines and runs ANALYZE.
4. [Verification](../scripts/load_graph.js) checks the column definitions,
   index definitions, type pairs, view names, population and full seed.
   Python independently computes every row of the first and last copies.
   The [full scan](../datasets/verify_copies.sql) checks every background row
   against its source position, including edge endpoints, owner, payload,
   identifier, version and timestamp. The full scan shares the SQL remapping
   functions with the loader. This is a deterministic reconstruction check,
   not an independent checksum of every row in an archived multi-GB dump.

The reproducibility target is the logical graph and its access paths.
Page placement, WAL, planner statistics and physical database bytes may vary.
The builder leaves authentication and other service tables empty. It does
not restore live sessions, run a timing campaign or inject network delay.

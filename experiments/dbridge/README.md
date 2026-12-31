# DBridge (manual reproduction)

This is a manual application of selected published query rewrites to the original Sequelize programs. No official DBridge binary, Java frontend, asynchronous submission runtime or cross-request result cache is included. The December 28 measurements use the frozen selection under baselines/APP/dbridge. The two generator stages here document how that selection was made. Run `python3 -B scripts/check_dbridge.py` from the repository root. It copies only the frozen inputs into a temporary tree, so an installed node_modules/sequelize is never counted as a workload.

## Frozen rule set · 2026-12-25 v1

For measurements use the [frozen rules](frozen-v1/RULES.md), [reviewed sites](frozen-v1/sites.csv) and [file lock](frozen-v1/lock.json). The lock digest is b53688d7fe3e8d0f642185edb86bc0fb364c8396eb2b20a9c82af95760ff4944. The frozen ledger corrects the enclosing function for two Keycloak sites (lines 33 and 48). Both belong to workflow. The corrections leave all programs and decisions unchanged.

For direct staging, use a clean checkout before installing npm dependencies. From the VisitWeave root, verify the lock before staging. The verifier also recomputes both generations of programs, checks the current selection and refuses to overwrite an existing output directory.

~~~sh
python3 -B experiments/dbridge/frozen-v1/verify.py
python3 -B experiments/dbridge/frozen-v1/verify.py --stage assembly_bom out/assembly-frozen
~~~

The English documentation release renames the rules file and updates its
digest in the lock. All pinned programs, source inputs and decisions retain
their original hashes. The previous lock at revision `208c2c2` had SHA-256
`91859cb1b17ac45f7deadb11817e059525f6c44e21d1f888ef97c652b13523ec`.

## Generation and review

Run from the VisitWeave repository root with Python 3.11+ and assertions enabled.

```sh
python3 -B experiments/dbridge/current.py
python3 -B experiments/dbridge/current.py --stage contao_navigation out/contao-dbridge
```

Choose a new output directory for each stage. The command checks the input and generated file hashes and materializes a self-contained business directory using the original models and connection setup. [current/manifest.json](current/manifest.json) selects the **21 current programs**. Resolve each path relative to this README. Eighteen reuse the earlier file. The three updated modules and their diffs live under [current](current/). The top-level prepare.py, sites.csv, programs and manifest.json refer to the first review snapshot. Use the frozen verifier above for v1 staging. Its --generate flag only writes missing generated files.

The [site ledger](current/sites.csv) identifies original source lines. The new [Contao](current/diffs/contao_navigation.diff) and [TYPO3](current/diffs/typo3_menu.diff) edits apply the set fold and, for Contao, predicate pushdown in [Emani et al., SIGMOD 2016, §5.1](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/equivsql-sigmod2016.pdf#page=8). Both use an unordered membership test over a single already batched result. [Keycloak](current/diffs/keycloak_attribute_inheritance.diff) applies unused-column elimination to the two ordered lists in a single query, following the [SIGMOD 2017 system paper, §2.1](https://www.cse.iitb.ac.in/~sudarsha/Pubs-dir/dbridge-tosql-sigmod2017.pdf#page=2). Local equivalence assumes deterministic text equality compatible with JS string membership and well-typed model fields. No rewrite crosses a recursive call or yields a new traversal order in this revision.

The earlier OpenMRS and ERPNext rewrites still depend on a manual proof about recursive calls. Deep10 still uses inline IN bindings in place of the parameter-table implementation described in the literature. These choices matter when interpreting protocol metrics.

## Local PostgreSQL verification

Use Node.js 18+, the dependencies locked under baselines, and a local PostgreSQL installation with initdb and pg_ctl. Run as an unprivileged user with permission to create a private Unix socket in /tmp.

```sh
npm ci --prefix baselines --ignore-scripts
export NODE_PATH="$PWD/baselines/node_modules"
export PGBIN="$(pg_config --bindir)"
python3 -B scripts/fixtures.py
node experiments/dbridge/test_bom.js
python3 -B experiments/dbridge/check_pg.py --current --boundary
python3 -B experiments/dbridge/check_pg.py --current
```

The last two commands initialize and stop temporary clusters. They do not use the large database images. Check for exit zero and 3 and 21 JSON records respectively. The checker compares complete responses against oracles and checks read/write state before rollback. For the three changed sites it also checks the executed SQL, the sets or ordered lists returned, and all remaining business SQL in order. Query logging and result inspection are test-only. Do not use these runs as performance samples.

When connecting a measurement harness, select the export specified by entry in the current manifest. Pass actor, input **and the active transaction** to the export. Install the same beforeFind transaction hook as the original harness. The joined programs issue raw reads that require the third argument. The old two-argument HTTP call site alone is insufficient.

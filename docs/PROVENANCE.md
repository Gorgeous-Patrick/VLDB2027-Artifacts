# Implementation provenance and execution boundaries

The December 23 controller imported the December 22 Atlas binding. That
binding pinned a December 21 Python-backend Jac tree and installed additional
code in each business process. The source revision recorded by the controller
was dd5985001e852ffa4cb39d0e43b1916ba4f5be2f. Comparing the frozen Jac files
with that revision found two capacity changes. In ttg_access_plan.py the
submission bound is 16,384. In ttg_recursive_call_sql.py the expansion limit
is 16,384 and the overflow probe reads up to 16,385. The original limits were
2,048 and 2,049. These changes are already in jac/. No capacity edit is
required.

scripts/install.py checks 2,305 frozen files and six overlay files against
docs/runtime.sha256. The unrelated bundled Bun executable was excluded.
The installer adds a checkout-local link in the active venv. Repeat the
installation if the checkout moves. Do not install a Jac distribution from
a package index. The test sources are additional files from the Jac tree.

scripts/runtime.py sets the captured flags and imports the bundled runtime.
overlay/probe123.py includes the Atlas edge handling. It uses shape.py,
owner_inline.py, bg_prepared.py and enqueue.py. The latter is evaluated in
the access-plan module after checking equality with upstream.py. Apply this
exactly once per business process, including Off. The default event sink in
the smoke launcher discards diagnostic events. This launcher verifies loading
and cannot replace the measurement observer.

| Component | Entry points |
|---|---|
| Compiler | jac/jaclang/compiler/driver/program.jac, compiler/frontend, compiler/passes |
| Traversal analysis and execution | jac/jaclang/runtime/ttg_dependencies.jac, ttg_access_plan.py, ttg_visit_region_runtime.py |
| Prediction | jac/jaclang/runtime/ttg_call_prediction.py, ttg_sqlregion.py |
| Graph storage and protocol | jac/jaclang/data/store.jac, pgwire.jac, pgpool.jac, query_planner.jac and data/impl |
| Access and request state | jac/jaclang/data/ttg_acl.jac, jac/jaclang/server/session.jac and runtime/ |
| Applications | workloads/APP/server.jac, operations.json, dataset/fixture.json |
| External arms | baselines/APP/sequelize and reformulator, nonmaterialized SQL view definitions |

## Source selection

The prepared server files include setup and inspection walkers. ERPNext uses
the corrected December 20 BOM fixture. The Contao departments and TYPO3
moderate graphs each contain 781 pages with five requests. The two RW
workflows share their mother's data. The recorded target_id fields are
native object identifiers from the captured setup. A new importer must bind
these to the new mapping for folder:1 and the unique active direct grant to
bob at time 100. Never use the captured ID for a new database.

The paired Deep10 inputs come from the December 23 helper and reformulator
directories. The other ports follow the external plans and the two current
menu selections. The archived toolchain references artifact
edf4bb3d88e6cac2acb133266667a5d5c067bd68, orm-refactoring
3b3e0985879072e6f9b9d15ab542d6dc030b677e and reformulator-analysis
0814180fc00794495f4027d2dd569cb199d9e28c. The generated JS is included.
A byte difference identifies changed source and does not by itself prove
semantic validity. No transformation tool was rerun for this package.

## Application provenance

These are operation-level ports over constructed data. They do not contain
the upstream deployments or establish performance for those deployments.

| Project | Reference commit |
|---|---|
| WASdev/sample.daytrader7 | 643d04c100f75898003b5c98cde6b5f5015c613a |
| openmrs/openmrs-core | 9119330f2d6fe27c7ca4a2881f749093a26efdbc |
| keycloak/keycloak | 632f214aa2d668e8b59920c3dfcc449da68254a4 |
| frappe/erpnext | 377d04a36ce3e5f779d32641b709ebefe7a4ddc0 |
| openfga/openfga | d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1 |
| apache/atlas | 22797f8164eec37b847b2abd0c5729d133245e86 |
| TYPO3/typo3 | 244c59f8d96ef12cedd413fe2f0ff1d507f88a9c |
| contao/contao | 0f0fe825e59e1c0a726c2a013828a67a5aa9b673 |

JDrive is an author-developed Jac application. The ten synthetic workloads
are identified by datasets/deep/catalog.py. They use three operations per
workflow. The remaining two workloads are read/write extensions.

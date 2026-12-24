# Local release checklist

## Verified on Linux

* Recomputed 53 data hashes and checked main and sensitivity process means.
  All six PNGs and the E2E LaTeX table match the paper files byte for byte
  with Matplotlib 3.10.5. Table 2 node and edge values match for all 21.
  Recomputed medians of 3.24 for protocol time and 16.23 for exchanges
  (Reformulator/Adaptive). DayTrader is the exception. The Off/Adaptive
  protocol median is 6.06 and HTTP geometric mean is 1.71.
* Installed 2,305 Jac files plus six overlay sources in a fresh linked
  free-threaded venv, with no package-index Jac. Verified the module paths,
  owner implementation, and enqueue hook. Compiled all 21 business modules.
* Ran 56 selected regressions, covering call counts, constant-one binding,
  dependency rows and the demand wait. A separate real PostgreSQL 18.6
  test passed 14 checks including duplicate targets, empty slots, pruning,
  overflow and permissions, with rollback and server shutdown.
* Rebuilt all selected fixture graphs and exercised the offline oracles.
  Parsed 134 JS modules and checked local requires. No full JS replay
  or online cross-system equivalence run was performed in this checkout.

## Open before public release

* Package the HTTP and protocol observer drivers, seed import, full volume
  builder, database restore workflow, read/write reset and state verification,
  supplemental proxy, scheduling and raw-log analysis for a clean host.
  A selection of run sections and a clone transform alone cannot regenerate
  the full study. Do not cite the archive replay as an independent rerun.
* Verify the JS dependencies and transformation tool from clean installations.
  Resolve machine-specific worker settings and document measured host details.
  Test the complete source-to-metrics loop on disposable small data.
* Review redistribution permissions, including menu ports, transformed code,
  third-party notices and the release license. The MIT text in jac/LICENSE
  applies to Jac. It makes no licensing grant for the entire archive.
  Inspect the staged tree and release metadata again before any publication.
* Use fresh runtime secrets and remap recorded native IDs. No historical
  JWT configuration, database credentials, Git submodules, large images
  or prior repository history are required for the included local checks.

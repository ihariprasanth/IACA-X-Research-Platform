# IACA-X handoff

## Workspace and commands

The original measurements used Python 3.12.14 on Windows. The simulator and services use the standard library. Run these commands from the root of the cloned project with Python 3.11 or later.

PowerShell:

```powershell
python -m unittest discover -s tests
python -m iacax.benchmark --out results/replay --slots 1000 --seeds 101 102 103 104 105
python scripts/pareto.py results/replay
python -m scripts.export_samples results/replay
python scripts/inspect_results.py results/replay
python -m scripts.forecast_screen --out results/forecast-replay.csv
python -m scripts.matched_edf --config results/replay/config.json --out results/edf-replay.csv
```

Bash can use `python3`, with identical arguments, from the workspace. Run each replay into a fresh directory. Benchmarks are serial. Budget several minutes for the 1,000-slot suite on this host. Quick sweep uses `--slots 80 --seeds 101`.

## Milestones

- DONE: environment audit, versioned contracts, seeded slot-based engine and ledger, bounded admission, strict representations and retry states.
- DONE: eight baselines including a max-min compute-share approximation, PSIS, five ablations, three parameter sensitivities and online forecast comparisons.
- DONE: 15 tested contract, event, policy and benchmark methods, including the isolated forbidden-loss audit test and an exhaustive small action-mask grid.
- DONE: preliminary nine-scenario sweep and separate 80-run forecast screen. Earlier outputs are retained under `results/smoke` and `results/main`.
- DONE: final canonical benchmark in `results/research` completed 765 audited runs in 299.6 seconds. Verified source hashes, group coverage, terminal totals and both SVGs. Its matched EDF screen added 80 audited held-out runs. Use the canonical config, manifest and paired data for final claims.
- PARTIAL: experimental scope and related work are documented. Forecasting is aggregate and training-free. Configurable scenarios are a selected screen. Explore additional class mixes, heavy-tail loads, fine-grained starvation, true application value and larger tenant populations in future work.
- NOT RUN: external load tests, physical crash fault injection and real workload validation.

Review [model](MODEL.md), [protocol](EXPERIMENT_PROTOCOL.md), [report](RESEARCH_REPORT.md) and [novelty](NOVELTY_REVIEW.md). The report documents the completion and freshness tradeoffs alongside latency. Acceptance of a transaction denotes simulated queue admission. Commit and acknowledgement are separately logged.




## Local demonstration and follow-up

- DONE: loopback HTTP console with atomic SQLite checkout receipts, compare-and-set snapshots and a bounded outcome stream. The browser showed a commit, replay and version advance. The API and simulator suite passed 20 tests. The bounded four-worker load check passed 120 requests.
- DONE: separate 45-run flash reservation experiment. The 50% candidate passed the optional completion guardrail and missed the critical completion target on ten held-out seeds.
- The canonical source hashes and all 765 run groupings still verify.

```powershell
python -m demo.server --port 8765
python -m scripts.local_load --out results/demo-load-replay.json
python -m experiments.reservation --out results/reservation-replay
```

See [local demo](LOCAL_DEMO.md) and [reservation report](RESERVATION_EXPERIMENT.md).


## Six-milestone follow-up

All six follow-up milestones were completed locally. The live policy benchmark and resource screen are isolated from the published 765-run dataset. Run the 31-test suite with `python -m unittest discover -s tests`. See the [numbered checklist](FOLLOWUP_CHECKLIST.md) for commands and results and the [operations runbook](LOCAL_OPERATIONS.md) for the secured local launch and recovery procedure.

## Deadline-Slack Recovery experiment

The opt-in scheduler lives in `experiments/recovery.py` and uses an isolated execution loop. Run `python -m experiments.recovery_trial --out results/deadline-recovery-replay`. The 210-run holdout met the primary targets only in CPU-only pressure against PSIS. It lost every bandwidth-only and mixed seed against PSIS. All 37 tests passed, and the canonical 765-run dataset still verifies. See the [experiment report](DEADLINE_RECOVERY.md) and [frozen configuration](../results/deadline-recovery/frozen_config.json).

## Dependency-aware PSIS follow-up

The isolated variant retains canonical snapshot deltas and promotes at most one eligible critical predecessor per slot. The frozen 300-run suite met point targets in all three ordered conditions and tied PSIS across three chain-free guardrails. The cheap variant met the same point targets with lower overhead. Separate loopback profiling verified 2,520 bounded HTTP operations; the live API exposes no explicit predecessor chain and was left unchanged. All 40 tests passed. See the [report and reproduction commands](DEPENDENCY_PSIS.md).

## Final-year delivery

The staged API runs a real SQLite reservation commit before a separate confirmation commit. It benchmarks FIFO, EDF, PSIS and a cheap dependency-aware PSIS variant through an isolated HTTP endpoint. It does not replace the original console sandbox. The console Project Results view reads immutable measured summaries with simulator and localhost provenance.

Use [report](FINAL_PROJECT.md) and [demo walkthrough](FINAL_DEMO.md) for launch, reproduction, results and limitations. The canonical outputs, prior experiment archives and existing SQLite data remain independent.

## Verified platform roadmap follow-up

The [follow-up report](PLATFORM_ROADMAP.md) contains the integrated results and commands. Verified 48 tests, 51 matched runs, eight soak runs, and five SimPy cross-check seeds. Browser-verified the saved A/B settings, restore, paired results and request trace. The original demo, canonical archive and prior benchmark outputs remain independent. An abandoned transport development pilot is outside the reported comparison.

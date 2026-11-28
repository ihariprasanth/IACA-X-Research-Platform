# Follow-up milestones

1. **Done — critical queue admission reservation.** 20 tests passed. The experimental engine matched canonical PSIS at zero headroom. Validation seeds 601–605 selected 12.5% headroom, and held-out seeds 701–710 showed exactly zero change in critical completion, p99 or optional completion. The optional guardrail passed and the critical target was missed. On diagnostic seed 701, even 50% headroom did not bind, and all 3,507 rejections were from the overall cap. The cap targets noncritical occupancy and reserves both entries and bytes without removing queued requests. [Frozen configuration](../results/admission/frozen_config.json) · [Results](../results/admission/summary.json).
2. **Done — live scheduling.** 20 tests passed. Checkout, snapshot publication, snapshot reads and outcome reads pass through FIFO, EDF or PSIS before SQLite execution. The first matched 1,080-request run produced mean checkout p95 of 60.1 / 46.8 / 43.9 ms for FIFO / EDF / PSIS. After operational middleware, the same load produced 56.8 / 39.5 / 42.1 ms. The ordering of EDF and PSIS reversed. Every run had one commit and matching outcome totals. The live adaptation uses canonical rankings on bounded microbatches and keeps all persistence and CAS rules in SQLite. [Initial CSV](../results/live-policy.csv) · [Final CSV](../results/live-policy-final.csv).
3. **Done — fault checks.** 23 tests passed, including a disconnected response followed by 32 duplicate retries, reopening committed state after an ungraceful process exit, and concurrent checkout and compare-and-set publication. This models process failure and response loss. [Tests](../tests/test_live_faults.py).
4. **Done — dashboard and CSV.** 24 tests passed. The browser ran flash seed 101 for 150 slots, showed PSIS critical p99 of 2,500 ms versus EDF at 1,900 ms, and downloaded a six-row CSV. The API admits one concurrent job, 80/150/250 offered slots, nine workloads and two distinct policies. [Demo guide](LOCAL_DEMO.md).
5. **Done — resource sensitivity.** 26 tests passed; 120 runs audited across eight conditions and seeds 801–805. Under slow subscribers and variable bandwidth, PSIS versus predictive had critical p99 2,766 vs 3,374 ms, critical completion 99.78% vs 99.84%, C1 age p95 5,340 vs 9,400 ms and C1 Jain 0.9444 vs 0.9416. The fixed total compute split into one or four worker bins showed no change in measured outcomes with the tested item sizes. A separate regression test exercises fragmentation for other sizes. The screen is synthetic and novelty remains unestablished. [Paired CSV](../results/resource-screen/paired.csv) · [Per-tenant metrics](../results/resource-screen/metrics.csv).
6. **Done — local operational foundations.** 31 tests passed. Secured startup, bearer binding, tenant-separated stock and receipts, independent rate buckets, health and tenant metrics, verified backup and fresh-file restore all passed. The secured mode is opt-in to preserve the original localhost demo. [Runbook](LOCAL_OPERATIONS.md).

## Reproduce

Run from the project root. Use Python 3.11+ and fresh output paths.

```text
python -m unittest discover -s tests
python -m experiments.admission --out results/admission-replay
python -m scripts.live_policy_benchmark --out results/live-policy-replay.csv
python -m experiments.resource_screen --out results/resource-screen-replay
python scripts/inspect_results.py results/research
```

The two experimental engine forks remain outside the canonical package to preserve published source provenance. Regression tests check parity with extensions disabled. No external service or GitHub remote was created.

# Dependency-aware PSIS

## Scope and method

This opt-in variant retains PSIS admission, debt, coalescing, and its receiver-version-verified snapshot deltas. It changes only dispatch order. When a queued critical successor is due within three slots, the scheduler considers an immediately eligible direct predecessor that fits the current CPU and wire budgets. It considers up to two candidates, and can move one earlier per slot. Runtime ordering, contract and capacity checks still apply. The cheap variant promotes the earliest eligible candidate without a rollout. The scored variant compares each candidate with the original PSIS ordering, promoting only if the projected gain in on-time critical IDs outweighs displaced IDs.

The bounded rollout repeats current CPU and outbound budgets over three slots and uses only the admitted queue. It respects version dependencies, verified delta bases and simulated idempotency. It approximates future PSIS deferral using current debt and pressure. It omits new arrivals, future link variation, loss-budget coalescing and acknowledgment fault dynamics. It offers no deadline guarantee. With no qualifying successor it scans the queue and exits before any rollout. The scored path runs at most three projections per qualifying slot.

The development seed was 991. Before evaluation, the suite froze seeds 1001–1010, 330 offered slots and five policies. CPU, wire and mixed cases use repeated-burst traces with explicit two-step transaction chains. Plain flash, unstructured repeated bursts and steady cases add no chains. Each comparator receives the same trace for a seed and condition. The primary point targets, relative to tuned PSIS, were at least +1 percentage point of critical on-time completion over all critical offers, at most −1 point of optional completion, and zero contract audit violations. Critical p99 is conditional on completion. Confidence intervals are paired seed-bootstrap estimates with ten seeds per condition. Transformed EDF also inherits the canonical representation switch's optional-pressure behavior.

## Held-out simulator results

The suite audited **300 runs** in 109.7 seconds with **zero contract violations**. An independent replay of every held-out bandwidth-only policy/seed pair found peak compute use of 22 out of 32 units. The most costly queued request requires four units, so compute could not block an otherwise eligible dispatch in those traces.

| Ordered case | On-time critical, scored / PSIS | Paired change and 95% CI | Seed wins/ties/losses | Optional change | Cheap change vs PSIS |
|---|---:|---:|---:|---:|---:|
| CPU-only | 22.96% / 20.86% | +2.11 pp [1.91, 2.28] | 10/0/0 | −0.03 pp | +1.88 pp |
| Bandwidth-only | 51.66% / 50.45% | +1.21 pp [0.68, 1.79] | 8/1/1 | −0.10 pp | +1.30 pp |
| Mixed | 69.36% / 68.07% | +1.29 pp [0.14, 2.50] | 6/0/4 | −0.03 pp | +1.01 pp |

Both variants met the point targets in the three ordered cases. For scored promotion, the bandwidth-only and mixed intervals include gains smaller than one point. Flash, unstructured burst and steady tied PSIS on outcome metrics on all 30 guardrail seeds. These guardrails do not test flash with added chains. Against transformed EDF, scored on-time completion in the ordered cases changed by +2.41, +11.15 and +6.55 pp. It trailed transformed EDF by 0.10 pp on plain flash and 0.05 pp on unstructured bursts. Plain EDF, complete intervals and all per-class results are in the data.

| Ordered case | Critical p99 scored / PSIS | Snapshot age p95 scored / PSIS | Rank and plan scored / cheap / PSIS |
|---|---:|---:|---:|
| CPU-only | 5,538 / 5,380 ms | 1,860 / 1,880 ms | 203 / 160 / 130 µs per slot |
| Bandwidth-only | 2,931 / 2,890 ms | 13,228 / 13,552 ms | 197 / 158 / 133 µs per slot |
| Mixed | 2,300 / 2,268 ms | 6,708 / 6,332 ms | 175 / 138 / 119 µs per slot |

Scored promotion improved the on-time share while raising the conditional p99 in all three ordered cases. It also aged snapshots in the mixed case. Mean total wire-byte changes were approximately −742, −155 and −171 bytes per trace. Critical tenant Jain completion fairness changed by less than 0.0001 in every ordered case. Snapshot fairness rose from 0.96736 to 0.97380 under bandwidth pressure and fell from 0.98298 to 0.98051 in mixed pressure. Cheap promotion achieved a higher bandwidth-only point estimate with lower overhead. The rollout did not show a consistent practical advantage over the cheaper variant.

The Python profiler on the same development trace measured 0.949 seconds cumulative in the original DSR planner, 0.062 seconds for the narrowed scored planner, and 0.020 seconds for the cheap planner. The narrowed planner ran 30 rollouts versus 397 original DSR projections. This profiles the skip path and narrower action set on identical development input. It does not compare wall time between independently seeded published studies.

## Separate loopback results

The local API exposes CAS snapshot publication and receipt-key idempotency. It does not expose queued predecessor chains or on-time communication contracts, so this benchmark exercised the existing FIFO, EDF and PSIS policies. Each of five repeats used the same 12 waves per scheduler and case on a fresh on-disk SQLite database. Each wave had one successful versioned stock publish, two unique checkouts and a duplicate, one intentionally stale version write, and reads of the stock and outcomes. Serial executes the six offers in fixed order. Burst releases the same offers through a six-worker barrier; OS arrival order can differ. Policy order rotates across repeats.

| Case | FIFO checkout p95 | EDF checkout p95 | PSIS checkout p95 |
|---|---:|---:|---:|
| Serial | 37.42 ms | 36.96 ms | 34.48 ms |
| Six-way bursts | 65.88 ms | 52.67 ms | 58.54 ms |

All **2,520 localhost HTTP requests** completed with expected statuses. All 30 databases ended with 24 unique receipts and the expected final stock and version. Each row above averages the run-level p95. Timed checkout state work was about 5.65–6.22 ms p95 across policies and cases. The end-to-end path also includes the dispatch tick, queuing, HTTP transport, and host scheduling. These measurements do not decompose that remainder or provide a real-world deadline result. The live scheduler, dashboard, security settings and user databases were untouched.

## Primary-source comparison

- Chetto, Silly and Bouchentouf study precedence-constrained real-time scheduling through release-time and deadline adjustments. Xu and Parnas give pre-run scheduling with explicit precedence and exclusion constraints. The underlying dependence between urgency and predecessor order is established. IACA-X's experiment applies a bounded online promotion to already admitted communication operations with dual compute and wire budgets. [Chetto et al., Real-Time Systems (1990)](https://link.springer.com/article/10.1007/BF00365326) · [Xu and Parnas, IEEE TSE (1990)](https://www.cse.yorku.ca/~jxu/IEEETSE90.pdf)
- Sha, Rajkumar and Lehoczky analyze temporary priority inheritance from a blocked task to a synchronization-resource holder. Lipari, Lamastra and Abeni extend reservations to tasks interacting through shared resources using bandwidth inheritance. Here an urgent dependent can promote a queued predecessor version, with no lock-holder priority ceiling or inherited reservation. [Priority Inheritance Protocols (1990)](https://www.cse.iitb.ac.in/~cs431/papers/pi-pcp.pdf) · [Task Synchronization in Reservation-Based Real-Time Systems](https://retis.santannapisa.it/~lipari/papers/lipari_lamastra_abeni_bwi.pdf)
- RFC 3229 identifies the base instance for HTTP delta encoding. RFC 9110 defines conditional requests and method idempotency, including If-Match for avoiding lost updates. IACA-X retains verified delta bases and idempotency/compare-and-set semantics while changing order. [RFC 3229](https://datatracker.ietf.org/doc/html/rfc3229) · [RFC 9110](https://datatracker.ietf.org/doc/html/rfc9110)

The supported contribution is a reproducible evaluation of dependency promotion alongside unchanged message-contract enforcement and snapshot handling, including a cheaper heuristic, known losses and operational cost. This review is targeted and neither establishes scientific novelty nor rules out equivalent prior implementations elsewhere.

## Artifacts and reproduction

Use a fresh output path from the project root. Bash can use `python3`.

```text
python -m unittest discover -s tests
python -m experiments.dependency_trial --out results/dependency-replay
python -m scripts.profile_dependency --out results/dependency-profile-replay.txt
python -m scripts.profile_loopback --out results/dependency-loopback-replay.csv
```

[Frozen config](../results/dependency-psis/frozen_config.json) · [Paired metrics](../results/dependency-psis/summary.json) · [Per-seed CSV](../results/dependency-psis/per_seed.csv) · [Development profile](../results/dependency-profile.txt) · [Loopback CSV](../results/dependency-loopback.csv)


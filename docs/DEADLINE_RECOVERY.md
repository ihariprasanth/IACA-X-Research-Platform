# Deadline-Slack Recovery

Deadline-Slack Recovery (DSR) is an opt-in experimental scheduler. It uses PSIS ranking, the existing transaction ledger, ordered stream guards, snapshot coalescing authorization, and admission limits. The experimental execution loop lives outside the canonical package. Baseline replay through the new loop matches the canonical loop when DSR is disabled.

## Planner

At each slot, the planner considers the admitted queue, current capacity after acknowledgment retries, known receiver versions, the commit ledger, current slow recipients and tenant debt. The four-slot lookahead uses exact observed current CPU and wire budgets and a causal conservative forecast for later slots. It takes the lower envelope of the current observation and four prior observations and reserves at most one quarter of each future budget for historical mean critical offered work. It does not obtain future arrivals or future capacity from the trace. The prediction ablation repeats the current budget and omits the reserve.

The reference rolls the current PSIS ordering forward with no extra action and full snapshot messages. The planner tests at most two eligible candidates of each kind per slot.

- **Verified delta** uses a known positive receiver base equal to the requested predecessor, delta opt-in, and the next pending snapshot version. It is evaluated when wire pressure is at least as high as CPU pressure. Unselected DSR snapshots normally use full representations. The execution shield verifies the base again at send time.
- **Optional deferral** skips one non-immediate C2 request for the current slot only. The extra deferral is eligible only in its first two slots, with at least two slots before deadline or expiry, low tenant debt and no redundant PSIS deferral at the initial budget.
- **Predecessor priority** moves an eligible ordered C0 item ahead of the reference when its direct queued C0 successor has a deadline inside the lookahead. The engine still checks ordering, receiver state, idempotency and capacity. The model has per-stream predecessor versions and cannot plan arbitrary cross-stream dependencies.

DSR compares the projected IDs that complete on time. It scores newly on-time critical IDs minus displaced IDs, breaks positive ties in favor of fewer displaced IDs, and keeps the no-action reference if no score improves net completion. It selects at most one action and replans with actual state at the next slot. The no-score ablation takes the first eligible candidate when the planner detects risk. The no-bottleneck-actions ablation keeps predecessor priority and removes selective delta and extra optional deferral.

The rollout keeps current queue priority fixed, applies at-slot CPU and byte limits, and approximates service and acknowledgment as one slot. It does not model future arrivals explicitly, future loss-budget coalescing, or network fault and retry dynamics within the horizon. It holds current slow-recipient state constant. Projected recovery counts can therefore differ from observed gains. Runtime freshness, expiration, fairness debt, transaction and resource guards still apply. This heuristic supplies no deadline or fairness guarantee. Ranking and lookahead overhead is measured separately in host microseconds per simulated slot. The lookahead scans Q queued jobs over H slots for each of up to six candidates plus reference.

## Frozen held-out protocol

A development trace used seed 899. The held-out suite froze seeds 901–910, 330 offered slots, 33 warm-up slots, 40 drain slots, a four-slot horizon and fixed budgets before running any holdout. A repeated-burst synthetic workload was augmented with isolated two-step ordered transaction streams. CPU-only used 11 units and 12,000 outbound bytes per slot, bandwidth-only 32 and 2,100, and mixed pressure 13 and 2,350. All policies receive the exact same input for each seed and case.

The primary comparator is tuned canonical PSIS. Plain EDF and EDF with canonical coalescing and legal delta are secondary baselines. The transformed EDF inherits the existing optional-pressure shedding behavior tied to the representation switch. Its deltas are always eligible when a base is verified, whereas DSR evaluates selective deltas against its own no-action full-snapshot reference.

The primary denominator is all offered critical operations after warm-up, including rejected and outstanding requests. A critical completion is on time if acknowledged by its end-of-slot deadline. The point targets are at least +1 percentage point critical on-time completion and no more than −1 percentage point optional completion. The semantic requirement is zero audit violations. Confidence intervals are descriptive 95% paired seed bootstrap intervals. Conditional p99 uses completed critical operations. Snapshot age and Jain completion fairness supplement the primary metrics.

Reproduce the run from the project root with `python -m experiments.recovery_trial --out results/deadline-recovery-replay`. Use `python3` on Bash if needed. [Frozen configuration](../results/deadline-recovery/frozen_config.json) · [Per-seed metrics](../results/deadline-recovery/per_seed.csv) · [Full paired comparisons](../results/deadline-recovery/summary.json)


## Results

The suite completed 210 audited runs in 156.3 seconds with zero contract violations. A separate resource check found that wire-only runs used at most 20 of 32 CPU units per slot. The largest request costs four units, so CPU could not exclude any otherwise eligible dispatch in that case. In CPU-only runs, the 12,000-byte budget exceeds the maximum payload volume that fits 11 units.

| Case | Critical on time, DSR / PSIS | Paired change and 95% CI | Optional completion change | Primary target |
|---|---:|---:|---:|---|
| CPU-only | 23.18% / 21.15% | +2.03 pp [1.87, 2.20] | <0.01 pp loss | Passed |
| Bandwidth-only | 35.76% / 53.10% | −17.34 pp [−18.93, −15.57] | −3.34 pp | Missed both |
| Mixed | 54.93% / 70.20% | −15.27 pp [−17.56, −13.09] | −5.19 pp | Missed both |

DSR won all ten CPU-only seeds against PSIS and lost all ten seeds in each of the other cases. Against plain EDF, critical on-time completion improved by 5.86, 26.62 and 38.70 pp in CPU-only, bandwidth-only and mixed conditions. Against EDF with snapshot transformations, the changes were +2.26, −6.08 and −9.82 pp. CPU-only optional completion fell 3.41 pp against transformed EDF, missing that comparator's optional guardrail.

| Case | Completed critical p99 DSR / PSIS | Snapshot p95 age DSR / PSIS | Planning plus rank DSR / PSIS |
|---|---:|---:|---:|
| CPU-only | 5,410 / 5,200 ms | 2,040 / 1,990 ms | 946 / 142 µs per slot |
| Bandwidth-only | 3,092 / 2,891 ms | 15,985 / 12,935 ms | 1,549 / 159 µs per slot |
| Mixed | 2,560 / 2,278 ms | 9,352 / 6,130 ms | 1,072 / 127 µs per slot |

Critical tenant Jain completion fairness was approximately 0.999–1.000 for both policies. These aggregate completion ratios do not establish a starvation bound. Timing is observed host overhead for planning and ranking only.

### What the ablations showed

- CPU-only used 141 predecessor promotions and selected no deltas or extra optional deferrals. Forecast and bottleneck-action ablations tied the full policy on critical on-time completion across all ten seeds. Recovery scoring improved on the first-eligible heuristic by 0.28 pp [0.12, 0.43]. The CPU-only result provides evidence for this predecessor-ordering configuration, rather than independent evidence for its forecast.
- In bandwidth-only, removing the bottleneck-specific actions reduced on-time completion by 0.62 pp. The first-eligible heuristic beat the score by 1.37 pp. The substantial loss against both transformation-capable baselines remained.
- In mixed conditions, the flat-budget ablation beat full DSR by 0.77 pp and the first-eligible heuristic beat it by 3.34 pp. The latter still trailed PSIS.
- The full policy selected no extra optional deferrals in the holdout, although a focused test demonstrated a legal deferral can recover a deadline. Runtime applied 50 DSR deltas versus 1,954 PSIS deltas in bandwidth-only and 33 versus 2,202 in mixed. That difference is consistent with a bandwidth penalty from selective delta use. The benchmark does not isolate that effect from other policy differences.

The evidence supports a CPU-only gain against PSIS on this workload. It does not support treating DSR as a general replacement for PSIS, claiming deadline guarantees or claiming novelty. The canonical simulator, dataset and live dashboard were preserved.

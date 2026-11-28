# IACA-X research report

## Abstract

This study tests whether a safety-shielded application scheduler can use recent load, deadline slack, freshness and tenant service debt to reduce critical tail latency. Seeded synthetic comparisons show that the combination improves over a representation-matched predictive baseline during CPU capacity loss and distribution shift. Flash overload remains unresolved. Removing the uncertainty margin leaves the reported paired outcomes unchanged in the tested grid. The simulator provides a reproducible framework for investigating these effects. Scientific novelty is unestablished.

## Method

The simulator uses a single discrete virtual clock, independent compute and link budgets, a bounded queue and explicit typed message contracts. It distinguishes transactional commits and acknowledgments, versioned display updates and opt-in optional loss. A replayed trace holds arrivals, capacities and faults constant. PSIS estimates pressure over a short horizon and greedily ranks legal candidates with deadline, freshness and debt terms. It shares the safety checks with FIFO, priority, weighted-share, max-min reference, EDF, reactive, adaptive and predictive policies. Five ablations and three configuration sensitivities isolate forecast, uncertainty, debt and representation effects. See [model and invariants](MODEL.md) and [experiment protocol](EXPERIMENT_PROTOCOL.md).

## Observed effects

P99 values are means of seed-level quantiles in ms, only for completed requests. Each percentage is the critical completion fraction over all offers. Intervals in the benchmark report are paired 95% bootstrap intervals across five seeds.

| Regime | Comparator | Critical p99, PSIS / comparator | Completion, PSIS / comparator |
|---|---|---:|---:|
| Capacity loss | predictive | 439 / 1,120 | 100% / 100% |
| Optional flood | predictive | 762 / 2,640 | 100% / 100% |
| Optional flood | EDF | 762 / 707 | 100% / 100% |
| Repeated-burst shift | predictive | 1,137 / 1,463 | 100% / 100% |
| Flash sale | predictive | 3,300 / 3,200 | 67.8% / 67.3% |
| Retry storm | predictive | 320 / 300 | 87.6% / 87.6% |

In the capacity-loss regime, the 61% critical p99 reduction versus predictive coincided with C1 p95 age falling from 1,941 to 1,481 ms and fresh deliveries rising from 68.5% to 73.3%. C2 completion fell from 97.5% to 86.0%. The result meets the exploratory latency target on that comparison and carries a material optional-service cost. The observed optional flood improvement depends on the comparator, since EDF was 55 ms faster and the paired interval spans both signs. Flash C1 p95 age rose from 10.20 to 10.32 s versus predictive, with only around 36% of snapshot offers yielding fresh delivery.

### Mechanisms

- In capacity loss, removing prediction raises critical p99 from 439 to 609 ms. In flash, removing prediction has no measured p99 effect. The adaptive and predictive baselines also tie on critical p99 in the highlighted regimes.
- Removing residual uncertainty produces no change in compared metrics in this grid. The risk flag commonly saturates where backlog and forecast already agree. This suite has no evidence that the residual margin adds value.
- Removing tenant debt cuts critical p99 from 762 to 580 ms during optional flood. Removing freshness urgency also reduces critical p99 in that regime, from 762 to 702 ms. The debt terms trade between objectives, with class-level results available in the paired data.
- In flash, disabling delta and coalescing raises C1 modeled wire bytes from 0.291 to 1.027 MB and improves C1 age from 10.32 to 6.70 s. Savings from reduced transmission and representation size are coupled in this ablation.
- In the separate forecast screen, flash EWMA MAE was 7.15 compute units/slot versus 15.23 for rolling mean. Both yielded 2,876 ms critical p99. Missing forecast yielded 2,758 ms. Forecast accuracy alone did not determine scheduling utility.

## Representation-matched EDF check

An additional 80-run screen used ten fresh seeds (301–310), four scenarios, 60 seconds of arrivals and 80% of the ordinary wire budget. EDF used reactive admission and the same snapshot transformations. PSIS kept its ramp-selected parameters. PSIS critical p99 was 390 versus 652 ms in capacity loss and 1,682 versus 2,166 ms in optional flood, with critical completion at about 100% in both. Capacity-loss optional completion again fell, from about 97% to 85%. Flash improved modestly against this comparator (3,392 versus 3,532 ms), with only about 69% critical completion. This check changes both the comparator and the offered regime. Its results complement the original benchmark.

## Artifacts

- [Benchmark table](../results/research/report.md) and [paired comparisons](../results/research/paired.csv)
- [Per-seed class and tenant metrics](../results/research/metrics.csv.gz) and [representative flash event audit](../results/research/events_flash.csv.gz)
- Representative [outcomes and queue waits](../results/research/samples_outcomes.csv.gz), [AoI and lag](../results/research/samples_freshness.csv.gz) and [forecast residuals](../results/research/samples_forecast.csv.gz) cover the first seed and six policies.
- [Time series](../results/research/time_series.svg) and [flash Pareto figure](../results/research/pareto.svg)
- [Tuning grid](../results/research/validation.csv), [forecast screen](../results/forecast_screen.csv), [matched EDF screen](../results/matched_edf.csv), [config](../results/research/config.json) and [manifest](../results/research/manifest.json)

## Related work and limits

[The primary-source review](NOVELTY_REVIEW.md) finds precedents in AoI, overload control, constrained scheduling, loss permissions and safety shielding. The contribution is currently the testbed and comparative data. No mathematical distinction from prior art is established.

This study models one dispatch pool and one link, perfectly observed present capacity, synthetic payload sizes and one in-memory ledger. It scales to the benchmark traces and up to 100 tenants in the published suite. No live API, dashboard, cache, batching, sub-slot timing, crash durability, trained multi-tenant predictor, complete SLO guarantee or network-level fault model has been validated. Deadline slack and load pressure approximate part of the conceptual optimization. Jain uses completion rather than isolated resource entitlement. The study lacks formal starvation bounds, a broad matrix of workload costs and independent real traces. The point estimates are exploratory.

A next experiment should reserve a small budget for eligible optional work during capacity loss, then test whether it recovers at least half the observed optional completion gap while keeping critical completion within 0.5 percentage points and critical p99 within one slot of current PSIS. Predeclare these margins and use new severity levels and at least ten independent seeds.



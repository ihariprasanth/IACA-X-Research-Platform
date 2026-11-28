# Critical dispatch reservation on 10× flash traffic

## Question and method

Can a work-conserving critical dispatch prefix improve critical completion by at least 1 percentage point while increasing critical p99 by at most 100 ms and reducing optional completion by at most 2 percentage points?

The experimental subclass uses the canonical PSIS configuration and the same safety checks, queue cap and admission rules. When PSIS signals overload, it promotes an earliest-deadline prefix of eligible C0 work that fits a fraction of current CPU and wire capacity. The normal scan uses any unused capacity. This is a dispatch reservation. Incoming transactions still compete for queue space. On this flash trace, the scheduler knows only the current slot resources. It uses full estimated bytes for reserved requests.

Validation seeds 401–405 compare PSIS against 25%, 50%, 75% and 100% reservation. Selection first filters on the mean optional guardrail, then maximizes mean critical completion, then minimizes critical p99 and the reservation fraction. The run writes the frozen configuration before simulating held-out seeds 501–510. The test compares only the selected fraction and unchanged PSIS. Both sets use the 1,000-slot flash workload with a 100-slot 10× spike and the published engine's warmup and drain settings. Neither set overlaps the canonical experiments or supplemental comparisons.

## Result

The 50% fraction was selected on validation. On ten held-out seeds, the mean changes below are reservation minus PSIS. Intervals are paired seed-bootstrap 95% intervals across 500 resamples.

| Outcome | PSIS | 50% reservation | Change and 95% interval |
|---|---:|---:|---:|
| Critical completion | 68.2458% | 68.2413% | −0.0045 pp [−0.0186, +0.0096] |
| Critical p99 | 3,300 ms | 3,300 ms | 0 ms [0, 0] |
| Optional completion | 43.3224% | 43.3225% | +0.0001 pp [−0.0098, +0.0114] |

**The experiment missed the critical completion target and passed the optional guardrail.** It establishes no material gain on this flash workload. A plausible explanation is that changing dispatch order cannot recover requests already rejected by the shared admission queue. Testing admission headroom would isolate that possibility. These trials did not change canonical PSIS or its published results.

Reproduce from the project root with `python -m experiments.reservation --out results/reservation-replay`. Use `python3` on Bash if needed. The [frozen config](../results/reservation/frozen_config.json) records source hashes. See [validation data](../results/reservation/validation.csv), [held-out metrics](../results/reservation/holdout.csv), and [summary](../results/reservation/summary.json). The shared [paired CSV](../results/reservation/paired.csv) retains the canonical convention of PSIS minus comparator, the reverse direction from this report.

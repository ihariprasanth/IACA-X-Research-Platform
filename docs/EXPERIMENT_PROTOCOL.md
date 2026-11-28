# Experiment protocol

Each request trace is generated once per scenario and seed and then reused by every policy in that run. The canonical suite uses 100 seconds of arrivals, excludes arrivals in the first 10 seconds from cohort metrics, and drains for 4 seconds. All 100 ms slots contribute to traces. The seed set is 101–105. Capacity is 16 compute units and 3,600 bytes per slot at baseline, with 2,800 bytes in the common 30–40% interval. Queue caps are 128 entries and 256,000 payload bytes. Costs are four, two and one compute units for C0, C1 and C2. Full message sizes are uniformly sampled synthetic values of 350–800 bytes. Delta bytes are modeled as one quarter of full bytes.

| Scenario | Synthetic intervention |
|---|---|
| steady | Independent Poisson counts of mean 1.2 C0, 2.2 C1 and 2.0 C2 requests per slot |
| ramp | Triangular rate multiplier up to 5× across all classes |
| flash | All classes surge 10× from second 30 through 39 |
| capacity_loss | Compute capacity drops to 8 units per slot from seconds 30–59 |
| optional_flood | C2 rate rises 14× in the middle 40 seconds |
| slow_stock | C1 rate triples and the first recipient becomes unwritable from second 30 through 39 |
| noisy_neighbor | 100 tenants, one producing about half of all offers |
| shift | Abrupt repeated 6× surges on a workload shape excluded from tuning |
| retry_storm | 20% duplicate injection probability on C0, periodic disconnects and missed acknowledgments |

## Selection and measurements

Reactive, adaptive, predictive and PSIS thresholds were chosen by grid search on ramp traces with seeds 31 and 32. Adaptive, predictive and PSIS also searched EWMA smoothing. The loss sums each class's fraction without a successful on-time response, weighting C0 fourfold. Static baselines use fixed rules. Test-seed values did not enter selection. Ramp is an in-family test with distinct seeds. Other test families are held out from parameter choice, although their synthetic construction is shared with the validation generator. Forecast state updates online, using only past slots to forecast t before observing its outcome. The 90% residual band uses prequential error tracking. This is a validation grid and an online filter, with no offline-trained model.

The window denominator for offered and useful rates is 90 seconds in the canonical run. Completed outcomes during drain count toward the originating cohort. Critical useful fraction counts successful acknowledged RPCs, including idempotent retries, while committed counts distinguish unique side effects. C1 useful fraction counts fresh delivered snapshots and measured p99 also includes explicitly stale deliveries. Jain's index uses per-tenant useful completion fractions within each class. An index near one can coexist with low delivery for all tenants. AoI is computed only after at least one version was received. Version lag is the delivery version relative to current source state. Bytes use modeled wire demand. CPU uses abstract units. Ranking wall time is incidental host timing.

Per-seed empirical quantiles interpolate sorted event latencies. Pairwise reports show means of seed-level quantiles and intervals from 500 paired bootstrap resamples. The five seeds support exploratory estimates. Extremely low p99 percentiles can be bounded by the simulator's 100 ms granularity. The frontier figure includes critical completion as a third dominance criterion, with labels showing completion. C1 AoI and fairness are available separately.

The supplemental forecast screening table uses seeds 201–205, 400 offered slots, fixed alpha 0.35 and threshold 0.75 on four scenarios. It evaluates EWMA, rolling mean, seasonal naive and missing-forecast fallback. Blank values for unavailable forecasts are intentional.

The matched EDF screen uses seeds 301–310, 600 offered slots, 80% bandwidth and four untouched traces per seed set. EDF shares reactive admission parameters and representation rules. PSIS is frozen to the canonical ramp-selected configuration.

Earlier `results/smoke` and `results/main` directories preserve intermediate measurements. Use `results/research` for final claims and provenance verification.


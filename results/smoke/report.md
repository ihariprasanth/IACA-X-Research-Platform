# IACA-X synthetic benchmark

144 audited runs. Seeds [101]. 80 offered-load slots at 100 ms each, first 10% excluded from cohort metrics. 40 drain slots.

Critical p99 is conditional on completed RPCs. Rates below include all offers.

| Scenario | Baseline | PSIS p99 ms | Baseline p99 ms | Paired difference 95% CI ms | PSIS useful % | Baseline useful % |
|---|---|---:|---:|---:|---:|---:|
| steady | fifo | 109 | 200 | -91 [-91, -91] | 100.0 | 100.0 |
| steady | priority | 109 | 109 | 0 [0, 0] | 100.0 | 100.0 |
| steady | fair | 109 | 800 | -691 [-691, -691] | 100.0 | 100.0 |
| steady | edf | 109 | 109 | 0 [0, 0] | 100.0 | 100.0 |
| steady | reactive | 109 | 109 | 0 [0, 0] | 100.0 | 100.0 |
| steady | adaptive | 109 | 109 | 0 [0, 0] | 100.0 | 100.0 |
| steady | predictive | 109 | 109 | 0 [0, 0] | 100.0 | 100.0 |
| ramp | fifo | 900 | 2800 | -1900 [-1900, -1900] | 100.0 | 95.2 |
| ramp | priority | 900 | 2600 | -1700 [-1700, -1700] | 100.0 | 95.7 |
| ramp | fair | 900 | 5501 | -4601 [-4601, -4601] | 100.0 | 95.7 |
| ramp | edf | 900 | 2200 | -1300 [-1300, -1300] | 100.0 | 98.1 |
| ramp | reactive | 900 | 2100 | -1200 [-1200, -1200] | 100.0 | 100.0 |
| ramp | adaptive | 900 | 2092 | -1192 [-1192, -1192] | 100.0 | 100.0 |
| ramp | predictive | 900 | 2092 | -1192 [-1192, -1192] | 100.0 | 100.0 |
| flash | fifo | 1500 | 2500 | -1000 [-1000, -1000] | 100.0 | 86.1 |
| flash | priority | 1500 | 900 | 600 [600, 600] | 100.0 | 83.5 |
| flash | fair | 1500 | 6465 | -4965 [-4965, -4965] | 100.0 | 86.1 |
| flash | edf | 1500 | 1600 | -100 [-100, -100] | 100.0 | 83.5 |
| flash | reactive | 1500 | 2200 | -700 [-700, -700] | 100.0 | 100.0 |
| flash | adaptive | 1500 | 2200 | -700 [-700, -700] | 100.0 | 100.0 |
| flash | predictive | 1500 | 2200 | -700 [-700, -700] | 100.0 | 100.0 |
| capacity_loss | fifo | 209 | 600 | -391 [-391, -391] | 100.0 | 100.0 |
| capacity_loss | priority | 209 | 200 | 9 [9, 9] | 100.0 | 100.0 |
| capacity_loss | fair | 209 | 2309 | -2100 [-2100, -2100] | 100.0 | 100.0 |
| capacity_loss | edf | 209 | 200 | 9 [9, 9] | 100.0 | 100.0 |
| capacity_loss | reactive | 209 | 200 | 9 [9, 9] | 100.0 | 100.0 |
| capacity_loss | adaptive | 209 | 200 | 9 [9, 9] | 100.0 | 100.0 |
| capacity_loss | predictive | 209 | 200 | 9 [9, 9] | 100.0 | 100.0 |
| optional_flood | fifo | 100 | 2223 | -2123 [-2123, -2123] | 100.0 | 100.0 |
| optional_flood | priority | 100 | 800 | -700 [-700, -700] | 100.0 | 100.0 |
| optional_flood | fair | 100 | 6830 | -6730 [-6730, -6730] | 100.0 | 100.0 |
| optional_flood | edf | 100 | 700 | -600 [-600, -600] | 100.0 | 100.0 |
| optional_flood | reactive | 100 | 2100 | -2000 [-2000, -2000] | 100.0 | 100.0 |
| optional_flood | adaptive | 100 | 2100 | -2000 [-2000, -2000] | 100.0 | 100.0 |
| optional_flood | predictive | 100 | 2100 | -2000 [-2000, -2000] | 100.0 | 100.0 |
| slow_stock | fifo | 314 | 2300 | -1986 [-1986, -1986] | 100.0 | 100.0 |
| slow_stock | priority | 314 | 2200 | -1886 [-1886, -1886] | 100.0 | 100.0 |
| slow_stock | fair | 314 | 8376 | -8062 [-8062, -8062] | 100.0 | 100.0 |
| slow_stock | edf | 314 | 1619 | -1305 [-1305, -1305] | 100.0 | 100.0 |
| slow_stock | reactive | 314 | 314 | 0 [0, 0] | 100.0 | 100.0 |
| slow_stock | adaptive | 314 | 314 | 0 [0, 0] | 100.0 | 100.0 |
| slow_stock | predictive | 314 | 314 | 0 [0, 0] | 100.0 | 100.0 |
| noisy_neighbor | fifo | 100 | 300 | -200 [-200, -200] | 100.0 | 100.0 |
| noisy_neighbor | priority | 100 | 100 | 0 [0, 0] | 100.0 | 100.0 |
| noisy_neighbor | fair | 100 | 1100 | -1000 [-1000, -1000] | 100.0 | 100.0 |
| noisy_neighbor | edf | 100 | 100 | 0 [0, 0] | 100.0 | 100.0 |
| noisy_neighbor | reactive | 100 | 100 | 0 [0, 0] | 100.0 | 100.0 |
| noisy_neighbor | adaptive | 100 | 100 | 0 [0, 0] | 100.0 | 100.0 |
| noisy_neighbor | predictive | 100 | 100 | 0 [0, 0] | 100.0 | 100.0 |
| shift | fifo | 600 | 2387 | -1787 [-1787, -1787] | 100.0 | 98.3 |
| shift | priority | 600 | 1100 | -500 [-500, -500] | 100.0 | 94.8 |
| shift | fair | 600 | 4787 | -4187 [-4187, -4187] | 100.0 | 98.3 |
| shift | edf | 600 | 1300 | -700 [-700, -700] | 100.0 | 94.8 |
| shift | reactive | 600 | 600 | 0 [0, 0] | 100.0 | 100.0 |
| shift | adaptive | 600 | 600 | 0 [0, 0] | 100.0 | 100.0 |
| shift | predictive | 600 | 600 | 0 [0, 0] | 100.0 | 100.0 |
| retry_storm | fifo | 300 | 400 | -100 [-100, -100] | 85.7 | 81.9 |
| retry_storm | priority | 300 | 300 | 0 [0, 0] | 85.7 | 85.7 |
| retry_storm | fair | 300 | 3811 | -3511 [-3511, -3511] | 85.7 | 85.7 |
| retry_storm | edf | 300 | 300 | 0 [0, 0] | 85.7 | 85.7 |
| retry_storm | reactive | 300 | 300 | 0 [0, 0] | 85.7 | 85.7 |
| retry_storm | adaptive | 300 | 300 | 0 [0, 0] | 85.7 | 85.7 |
| retry_storm | predictive | 300 | 300 | 0 [0, 0] | 85.7 | 85.7 |

See paired.csv for all classes, metrics, ablations and sensitivity runs. Confidence intervals resample paired seed differences; five seeds are exploratory.

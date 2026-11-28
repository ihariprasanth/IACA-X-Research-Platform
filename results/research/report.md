# IACA-X synthetic benchmark

765 audited runs. Seeds [101, 102, 103, 104, 105]. 1000 offered-load slots at 100 ms each, first 10% excluded from cohort metrics. 40 drain slots.

Critical p99 is conditional on completed RPCs. Rates below include all offers.

| Scenario | Baseline | PSIS p99 ms | Baseline p99 ms | Paired difference 95% CI ms | PSIS useful % | Baseline useful % |
|---|---|---:|---:|---:|---:|---:|
| steady | fifo | 124 | 1249 | -1124 [-1546, -747] | 100.0 | 100.0 |
| steady | priority | 124 | 403 | -279 [-739, -19] | 100.0 | 100.0 |
| steady | fair | 124 | 7383 | -7259 [-9080, -5217] | 100.0 | 100.0 |
| steady | edf | 124 | 404 | -280 [-460, -100] | 100.0 | 100.0 |
| steady | reactive | 124 | 124 | 0 [0, 0] | 100.0 | 100.0 |
| steady | adaptive | 124 | 124 | 0 [0, 0] | 100.0 | 100.0 |
| steady | predictive | 124 | 124 | 0 [0, 0] | 100.0 | 100.0 |
| steady | max_min | 124 | 1720 | -1596 [-2060, -1172] | 100.0 | 100.0 |
| ramp | fifo | 3300 | 3120 | 180 [140, 200] | 91.1 | 84.3 |
| ramp | priority | 3300 | 3120 | 180 [140, 200] | 91.1 | 84.3 |
| ramp | fair | 3300 | 14297 | -10997 [-12732, -9763] | 91.1 | 84.1 |
| ramp | edf | 3300 | 3131 | 169 [129, 200] | 91.1 | 84.6 |
| ramp | reactive | 3300 | 3200 | 100 [100, 100] | 91.1 | 90.6 |
| ramp | adaptive | 3300 | 3200 | 100 [100, 100] | 91.1 | 90.6 |
| ramp | predictive | 3300 | 3200 | 100 [100, 100] | 91.1 | 90.6 |
| ramp | max_min | 3300 | 3260 | 40 [0, 80] | 91.1 | 84.5 |
| flash | fifo | 3300 | 3200 | 100 [100, 100] | 67.8 | 64.4 |
| flash | priority | 3300 | 3200 | 100 [100, 100] | 67.8 | 64.9 |
| flash | fair | 3300 | 12540 | -9240 [-11243, -7816] | 67.8 | 64.6 |
| flash | edf | 3300 | 3200 | 100 [100, 100] | 67.8 | 65.2 |
| flash | reactive | 3300 | 3200 | 100 [100, 100] | 67.8 | 67.1 |
| flash | adaptive | 3300 | 3200 | 100 [100, 100] | 67.8 | 67.3 |
| flash | predictive | 3300 | 3200 | 100 [100, 100] | 67.8 | 67.3 |
| flash | max_min | 3300 | 3320 | -20 [-60, 0] | 67.8 | 64.4 |
| capacity_loss | fifo | 439 | 3800 | -3361 [-3523, -3200] | 100.0 | 99.2 |
| capacity_loss | priority | 439 | 3860 | -3421 [-3544, -3300] | 100.0 | 99.3 |
| capacity_loss | fair | 439 | 20758 | -20320 [-22076, -17942] | 100.0 | 98.9 |
| capacity_loss | edf | 439 | 3320 | -2882 [-3027, -2616] | 100.0 | 99.5 |
| capacity_loss | reactive | 439 | 1564 | -1126 [-1487, -766] | 100.0 | 100.0 |
| capacity_loss | adaptive | 439 | 1120 | -681 [-921, -460] | 100.0 | 100.0 |
| capacity_loss | predictive | 439 | 1120 | -681 [-921, -460] | 100.0 | 100.0 |
| capacity_loss | max_min | 439 | 4380 | -3941 [-3984, -3900] | 100.0 | 99.2 |
| optional_flood | fifo | 762 | 2500 | -1738 [-1880, -1618] | 100.0 | 100.0 |
| optional_flood | priority | 762 | 2500 | -1738 [-1880, -1618] | 100.0 | 100.0 |
| optional_flood | fair | 762 | 22374 | -21613 [-23882, -19676] | 100.0 | 100.0 |
| optional_flood | edf | 762 | 707 | 55 [-80, 168] | 100.0 | 100.0 |
| optional_flood | reactive | 762 | 2700 | -1938 [-2038, -1856] | 100.0 | 100.0 |
| optional_flood | adaptive | 762 | 2640 | -1878 [-2000, -1760] | 100.0 | 100.0 |
| optional_flood | predictive | 762 | 2640 | -1878 [-2000, -1760] | 100.0 | 100.0 |
| optional_flood | max_min | 762 | 3029 | -2267 [-2434, -2139] | 100.0 | 100.0 |
| slow_stock | fifo | 2139 | 5113 | -2974 [-4064, -2095] | 100.0 | 99.9 |
| slow_stock | priority | 2139 | 5147 | -3008 [-4082, -2158] | 100.0 | 99.9 |
| slow_stock | fair | 2139 | 26480 | -24342 [-25849, -23188] | 100.0 | 99.9 |
| slow_stock | edf | 2139 | 4819 | -2680 [-3900, -1633] | 100.0 | 99.9 |
| slow_stock | reactive | 2139 | 2209 | -70 [-150, 0] | 100.0 | 100.0 |
| slow_stock | adaptive | 2139 | 2173 | -34 [-72, 0] | 100.0 | 100.0 |
| slow_stock | predictive | 2139 | 2173 | -34 [-72, 0] | 100.0 | 100.0 |
| slow_stock | max_min | 2139 | 7550 | -5412 [-6436, -4326] | 100.0 | 100.0 |
| noisy_neighbor | fifo | 120 | 1380 | -1260 [-1540, -940] | 100.0 | 100.0 |
| noisy_neighbor | priority | 120 | 500 | -380 [-700, -60] | 100.0 | 100.0 |
| noisy_neighbor | fair | 120 | 8994 | -8874 [-10513, -7021] | 100.0 | 100.0 |
| noisy_neighbor | edf | 120 | 408 | -288 [-420, -122] | 100.0 | 100.0 |
| noisy_neighbor | reactive | 120 | 120 | 0 [0, 0] | 100.0 | 100.0 |
| noisy_neighbor | adaptive | 120 | 120 | 0 [0, 0] | 100.0 | 100.0 |
| noisy_neighbor | predictive | 120 | 120 | 0 [0, 0] | 100.0 | 100.0 |
| noisy_neighbor | max_min | 120 | 2207 | -2087 [-2418, -1784] | 100.0 | 100.0 |
| shift | fifo | 1137 | 2760 | -1623 [-1688, -1560] | 100.0 | 88.5 |
| shift | priority | 1137 | 2720 | -1583 [-1640, -1525] | 100.0 | 87.8 |
| shift | fair | 1137 | 15801 | -14664 [-16186, -12983] | 100.0 | 86.1 |
| shift | edf | 1137 | 1725 | -587 [-745, -472] | 100.0 | 89.7 |
| shift | reactive | 1137 | 1708 | -571 [-728, -416] | 100.0 | 100.0 |
| shift | adaptive | 1137 | 1463 | -326 [-502, -185] | 100.0 | 100.0 |
| shift | predictive | 1137 | 1463 | -326 [-502, -185] | 100.0 | 100.0 |
| shift | max_min | 1137 | 3007 | -1869 [-1944, -1779] | 100.0 | 89.2 |
| retry_storm | fifo | 320 | 2000 | -1680 [-1820, -1540] | 87.6 | 87.0 |
| retry_storm | priority | 320 | 1400 | -1080 [-1750, -460] | 87.6 | 87.3 |
| retry_storm | fair | 320 | 14548 | -14228 [-18030, -11434] | 87.6 | 87.4 |
| retry_storm | edf | 320 | 660 | -340 [-380, -300] | 87.6 | 87.4 |
| retry_storm | reactive | 320 | 300 | 20 [0, 60] | 87.6 | 87.6 |
| retry_storm | adaptive | 320 | 300 | 20 [0, 60] | 87.6 | 87.6 |
| retry_storm | predictive | 320 | 300 | 20 [0, 60] | 87.6 | 87.6 |
| retry_storm | max_min | 320 | 2409 | -2089 [-2210, -1999] | 87.6 | 87.6 |

See paired.csv for all classes, metrics, ablations and sensitivity runs. Confidence intervals resample paired seed differences; five seeds are exploratory.

# Benchmark results

Data: 739,498 crashes, years 2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023.

| Data | Records | Index build (s) | Index memory (MB) | Scan median (ms) | Index median (ms) | Speedup | Queries to repay build |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2015 | 32,538 | 0.05 | 40.5 | 2.559 | 0.002 | 1215.9x | 19 |
| 2015-2016 | 113,797 | 0.16 | 135.8 | 9.077 | 0.413 | 22.0x | 18 |
| 2015-2017 | 203,326 | 0.32 | 216.6 | 16.328 | 0.730 | 22.4x | 21 |
| 2015-2018 | 285,688 | 0.48 | 306.5 | 23.031 | 1.006 | 22.9x | 22 |
| 2015-2019 | 373,584 | 0.59 | 389.7 | 29.949 | 1.405 | 21.3x | 21 |
| 2015-2020 | 464,264 | 1.07 | 480.2 | 37.567 | 1.589 | 23.6x | 30 |
| 2015-2021 | 558,249 | 1.18 | 575.4 | 46.236 | 2.127 | 21.7x | 28 |
| 2015-2022 | 651,626 | 1.48 | 696.3 | 53.635 | 2.519 | 21.3x | 30 |
| 2015-2023 | 739,498 | 1.82 | 790.0 | 59.424 | 2.788 | 21.3x | 33 |

## Drill-down facet counts (one count per value of every scenario attribute)

Latency budget for interactive use: 100 ms.

| Data | Records | Scan median (ms) | Index median (ms) | Index p95 (ms) | Scan within budget? | Index within budget (median)? |
|---|---:|---:|---:|---:|---|---|
| 2015 | 32,538 | 14.8 | 1.5 | 5.3 | yes | yes |
| 2015-2016 | 113,797 | 62.3 | 10.9 | 20.6 | yes | yes |
| 2015-2017 | 203,326 | 108.7 | 22.6 | 39.6 | no | yes |
| 2015-2018 | 285,688 | 151.5 | 29.1 | 55.2 | no | yes |
| 2015-2019 | 373,584 | 201.2 | 36.3 | 70.2 | no | yes |
| 2015-2020 | 464,264 | 241.8 | 46.2 | 88.1 | no | yes |
| 2015-2021 | 558,249 | 289.5 | 58.5 | 121.7 | no | yes |
| 2015-2022 | 651,626 | 347.4 | 67.6 | 139.2 | no | yes |
| 2015-2023 | 739,498 | 392.3 | 76.8 | 167.4 | no | yes |

## By selectivity at the largest size (739,498 records)

| Smallest candidate set | Queries | Scan median (ms) | Index median (ms) | Speedup |
|---|---:|---:|---:|---:|
| rare (<1%) | 20 | 45.523 | 0.032 | 1432.9x |
| medium (1-10%) | 30 | 53.362 | 1.379 | 38.7x |
| common (>=10%) | 150 | 60.219 | 4.660 | 12.9x |

All 1800 timed queries returned identical results from both engines.

## Exhaustive ranking (deaths_per_crash, 1-2 conditions, min support 100, 739,498 records)

| Method | Seconds | Scenarios | Same result |
|---|---:|---:|---|
| Index (posting intersections) | 5.12 | 268 | yes |
| One-pass group-by | 18.37 | 268 | |

# T02 Benchmark Results — `bo-gen-v1-core64`

## 1. Cost, Calls & Efficiency Pareto

| Arm | n | Avg Calls | Opus Calls | Avg Sec | Avg Words | Words/Syl | Cost (Nov26) | Cost (Dec26) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline@dm` | 64 | 1.00 | 0.00 | 4.23 | 97.1 | 0.826 | $0.0000 | $0.0000 |
| `cn-budget-direct` | 64 | 3.11 | 0.00 | 8.15 | 98.1 | 0.831 | $1.8484 | $3.6967 |
| `cn-frontier-direct` | 64 | 5.00 | 3.00 | 56.21 | 92.7 | 0.786 | $1.4303 | $2.8605 |
| `src10@argon` | 64 | 1.00 | 0.00 | 6.64 | 98.5 | 0.834 | $0.2093 | $0.4185 |
| `src10@flash` | 64 | 1.00 | 0.00 | 41.75 | 99.7 | 0.851 | $1.1320 | $2.2640 |
| `src10@opus` | 64 | 1.00 | 1.00 | 6.14 | 96.4 | 0.817 | $0.0000 | $0.0000 |
| `src10@sonnet` | 64 | 1.00 | 0.00 | 3.05 | 99.4 | 0.844 | $0.0000 | $0.0000 |
| `v42@standard` | 64 | 5.34 | 4.38 | 192.14 | 101.9 | 0.863 | $3.0368 | $6.0735 |

## 2. Pointwise Judge Scores (Work-Clustered 95% CIs)

### `atomic-clause-mqm@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 97.78 [95.70, 99.09] | 1 | 1 | 58 |
| `v42@standard` | 64 | 97.49 [95.90, 98.62] | 1 | 1 | 56 |
| `cn-budget-direct` | 64 | 97.37 [95.26, 99.06] | 1 | 1 | 57 |
| `src10@opus` | 64 | 96.56 [94.21, 98.24] | 2 | 1 | 53 |
| `src10@argon` | 64 | 92.67 [89.51, 95.65] | 5 | 6 | 42 |
| `baseline@dm` | 64 | 90.86 [87.43, 93.61] | 7 | 9 | 39 |
| `src10@flash` | 64 | 85.50 [76.77, 92.60] | 94 | 10 | 49 |
| `src10@sonnet` | 64 | 76.18 [70.73, 80.88] | 28 | 28 | 17 |

### `atomic-clause-mqm@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 88.35 [84.59, 91.68] | 6 | 8 | 31 |
| `v42@standard` | 64 | 87.06 [83.78, 90.31] | 5 | 13 | 25 |
| `cn-budget-direct` | 64 | 84.21 [80.27, 88.12] | 10 | 18 | 28 |
| `src10@opus` | 64 | 83.27 [78.87, 86.98] | 11 | 19 | 21 |
| `src10@argon` | 64 | 75.24 [69.48, 80.05] | 22 | 33 | 15 |
| `baseline@dm` | 64 | 70.10 [65.23, 74.49] | 39 | 35 | 7 |
| `src10@flash` | 64 | 68.20 [60.97, 75.13] | 128 | 36 | 12 |
| `src10@sonnet` | 64 | 59.78 [55.91, 63.94] | 54 | 48 | 0 |

### `bdrc@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 95.36 [94.55, 96.14] | 2 | 0 | 46 |
| `cn-budget-direct` | 64 | 95.00 [94.08, 95.89] | 3 | 0 | 43 |
| `v42@standard` | 64 | 94.86 [94.12, 95.59] | 4 | 0 | 42 |
| `src10@argon` | 64 | 93.30 [92.16, 94.38] | 8 | 1 | 28 |
| `src10@opus` | 64 | 93.28 [92.19, 94.39] | 6 | 0 | 29 |
| `baseline@dm` | 64 | 93.08 [92.38, 93.98] | 4 | 0 | 23 |
| `src10@sonnet` | 64 | 85.77 [83.44, 88.22] | 42 | 12 | 8 |
| `src10@flash` | 64 | 82.81 [75.48, 90.28] | 23 | 8 | 31 |

### `bdrc@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 84.97 [83.66, 86.34] | 8 | 6 | 3 |
| `v42@standard` | 64 | 84.92 [83.80, 86.03] | 5 | 6 | 0 |
| `src10@opus` | 64 | 83.83 [82.53, 85.22] | 7 | 9 | 0 |
| `cn-budget-direct` | 64 | 83.50 [81.98, 85.09] | 12 | 11 | 1 |
| `src10@argon` | 64 | 81.78 [80.16, 83.59] | 21 | 17 | 1 |
| `baseline@dm` | 64 | 81.41 [80.02, 82.89] | 18 | 14 | 0 |
| `src10@flash` | 64 | 73.39 [66.84, 80.02] | 41 | 14 | 1 |
| `src10@sonnet` | 64 | 73.17 [70.75, 75.61] | 65 | 38 | 0 |

### `evidence-armed-judge@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `v42@standard` | 64 | 99.28 [99.22, 99.34] | 0 | 0 | 64 |
| `cn-budget-direct` | 64 | 98.69 [97.87, 99.38] | 1 | 1 | 61 |
| `cn-frontier-direct` | 64 | 98.68 [97.82, 99.36] | 0 | 0 | 61 |
| `src10@argon` | 64 | 95.64 [93.26, 97.39] | 5 | 3 | 52 |
| `src10@opus` | 64 | 95.58 [92.93, 97.76] | 5 | 4 | 53 |
| `baseline@dm` | 64 | 93.24 [90.77, 95.55] | 7 | 6 | 44 |
| `src10@flash` | 64 | 86.42 [78.63, 93.89] | 116 | 9 | 53 |
| `src10@sonnet` | 64 | 80.19 [74.63, 84.28] | 33 | 24 | 23 |

### `evidence-armed-judge@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 89.65 [85.67, 93.00] | 9 | 13 | 41 |
| `v42@standard` | 64 | 86.12 [81.35, 90.44] | 17 | 13 | 33 |
| `src10@opus` | 64 | 84.65 [80.80, 88.26] | 14 | 17 | 25 |
| `cn-budget-direct` | 64 | 81.58 [77.18, 85.84] | 20 | 21 | 24 |
| `src10@argon` | 64 | 77.22 [71.65, 82.01] | 29 | 28 | 15 |
| `baseline@dm` | 64 | 71.63 [66.95, 77.21] | 51 | 31 | 13 |
| `src10@flash` | 64 | 70.21 [63.53, 77.34] | 142 | 31 | 15 |
| `src10@sonnet` | 64 | 63.80 [59.04, 68.37] | 76 | 43 | 9 |

### `strict-bdrc-v2@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-budget-direct` | 64 | 97.64 [97.02, 98.19] | 2 | 0 | 58 |
| `cn-frontier-direct` | 64 | 97.38 [96.66, 98.00] | 1 | 0 | 53 |
| `v42@standard` | 64 | 96.88 [96.20, 97.36] | 0 | 0 | 53 |
| `src10@opus` | 64 | 95.19 [93.89, 96.52] | 4 | 1 | 44 |
| `src10@argon` | 64 | 95.17 [93.92, 96.38] | 6 | 1 | 42 |
| `baseline@dm` | 64 | 93.42 [91.78, 94.86] | 8 | 3 | 33 |
| `src10@flash` | 64 | 86.47 [79.53, 92.88] | 26 | 8 | 45 |
| `src10@sonnet` | 64 | 86.09 [83.77, 88.00] | 32 | 11 | 10 |

### `strict-bdrc-v2@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 90.48 [89.41, 91.64] | 5 | 4 | 34 |
| `src10@opus` | 64 | 89.30 [88.20, 90.27] | 1 | 2 | 22 |
| `v42@standard` | 64 | 89.22 [88.22, 90.19] | 2 | 3 | 26 |
| `cn-budget-direct` | 64 | 88.47 [86.86, 90.06] | 6 | 7 | 27 |
| `src10@argon` | 64 | 85.11 [82.95, 87.28] | 17 | 12 | 10 |
| `baseline@dm` | 64 | 84.05 [82.06, 85.89] | 21 | 15 | 6 |
| `src10@sonnet` | 64 | 78.39 [75.83, 80.67] | 46 | 31 | 5 |
| `src10@flash` | 64 | 78.31 [71.78, 84.70] | 39 | 11 | 11 |

## 3. Multi-Family Bradley-Terry Elo Arena

| Rank | Arm | Pooled Elo (95% CI) | Win Rate | Games |
|---:|---|---:|---:|---:|
| 1 | `v42@standard` | 1608.1 [1579.0, 1642.8] | 66.6% | 960 |
| 2 | `cn-frontier-direct` | 1586.6 [1557.0, 1622.4] | 63.4% | 960 |
| 3 | `cn-budget-direct` | 1584.6 [1547.3, 1618.1] | 63.1% | 960 |
| 4 | `src10@opus` | 1495.6 [1469.2, 1529.0] | 44.7% | 768 |
| 5 | `src10@argon` | 1375.9 [1330.8, 1414.2] | 22.2% | 576 |
| 6 | `baseline@dm` | 1349.1 [1298.5, 1384.1] | 22.3% | 768 |

## 4. Pairwise Head-to-Head & Length Control (`β₀`)

| Judge | Pair (A vs B) | W_B / W_A / T | B Win% (Decided) | Order Cons. | `β₀` (p) | Longer Win% |
|---|---|---:|---:|---:|---:|---:|
| `argon` | `baseline@dm` vs `cn-budget-direct` | 55/4/5 | 93.2% | 89.1% | 2.63 (p=0.000) | 48.2% |
| `argon` | `baseline@dm` vs `cn-frontier-direct` | 47/8/9 | 85.5% | 82.8% | 2.20 (p=0.000) | 46.2% |
| `argon` | `baseline@dm` vs `src10@opus` | 43/11/10 | 79.6% | 85.9% | 1.40 (p=0.000) | 51.0% |
| `argon` | `baseline@dm` vs `v42@standard` | 51/2/11 | 96.2% | 81.2% | 5.04 (p=0.001) | 66.7% |
| `argon` | `cn-budget-direct` vs `cn-frontier-direct` | 12/41/11 | 22.6% | 75.0% | -0.90 (p=0.016) | 75.0% |
| `argon` | `src10@argon` vs `cn-budget-direct` | 49/10/5 | 83.0% | 82.8% | 1.76 (p=0.000) | 69.5% |
| `argon` | `src10@argon` vs `cn-frontier-direct` | 42/9/13 | 82.3% | 84.4% | 2.10 (p=0.000) | 41.7% |
| `argon` | `src10@argon` vs `v42@standard` | 47/7/10 | 87.0% | 78.1% | 2.24 (p=0.000) | 52.0% |
| `argon` | `src10@opus` vs `cn-budget-direct` | 51/8/5 | 86.4% | 84.4% | 1.89 (p=0.000) | 60.8% |
| `argon` | `src10@opus` vs `cn-frontier-direct` | 44/12/8 | 78.6% | 82.8% | 1.60 (p=0.000) | 42.0% |
| `argon` | `src10@opus` vs `v42@standard` | 41/8/15 | 83.7% | 75.0% | 1.45 (p=0.002) | 66.7% |
| `argon` | `v42@standard` vs `cn-budget-direct` | 25/17/22 | 59.5% | 60.9% | 0.38 (p=0.289) | 43.6% |
| `argon` | `v42@standard` vs `cn-frontier-direct` | 20/30/14 | 40.0% | 64.1% | -0.04 (p=0.939) | 62.5% |
| `gpt54` | `baseline@dm` vs `cn-budget-direct` | 31/19/14 | 62.0% | 76.6% | 0.44 (p=0.144) | 57.5% |
| `gpt54` | `baseline@dm` vs `cn-frontier-direct` | 37/13/14 | 74.0% | 78.1% | 1.52 (p=0.001) | 50.0% |
| `gpt54` | `baseline@dm` vs `src10@opus` | 34/16/14 | 68.0% | 76.6% | 0.77 (p=0.012) | 51.1% |
| `gpt54` | `baseline@dm` vs `v42@standard` | 38/13/13 | 74.5% | 76.6% | 0.95 (p=0.006) | 68.8% |
| `gpt54` | `cn-budget-direct` vs `cn-frontier-direct` | 25/23/16 | 52.1% | 71.9% | 0.19 (p=0.604) | 55.3% |
| `gpt54` | `src10@argon` vs `cn-budget-direct` | 45/11/8 | 80.4% | 79.7% | 1.47 (p=0.000) | 62.5% |
| `gpt54` | `src10@argon` vs `cn-frontier-direct` | 40/13/11 | 75.5% | 78.1% | 1.60 (p=0.000) | 56.0% |
| `gpt54` | `src10@argon` vs `v42@standard` | 41/11/12 | 78.8% | 79.7% | 1.38 (p=0.000) | 62.5% |
| `gpt54` | `src10@opus` vs `cn-budget-direct` | 21/26/17 | 44.7% | 71.9% | -0.12 (p=0.689) | 34.2% |
| `gpt54` | `src10@opus` vs `cn-frontier-direct` | 28/25/11 | 52.8% | 81.2% | 0.14 (p=0.661) | 51.1% |
| `gpt54` | `src10@opus` vs `v42@standard` | 24/20/20 | 54.5% | 68.8% | 0.25 (p=0.505) | 53.5% |
| `gpt54` | `v42@standard` vs `cn-budget-direct` | 19/23/22 | 45.2% | 62.5% | -0.24 (p=0.461) | 44.7% |
| `gpt54` | `v42@standard` vs `cn-frontier-direct` | 26/25/13 | 51.0% | 78.1% | 0.16 (p=0.703) | 46.9% |
| `opus` | `baseline@dm` vs `cn-budget-direct` | 46/11/7 | 80.7% | 82.8% | 1.42 (p=0.000) | 51.8% |
| `opus` | `baseline@dm` vs `cn-frontier-direct` | 52/6/6 | 89.7% | 89.1% | 3.22 (p=0.000) | 40.7% |
| `opus` | `baseline@dm` vs `src10@opus` | 47/6/11 | 88.7% | 76.6% | 2.64 (p=0.000) | 52.9% |
| `opus` | `baseline@dm` vs `v42@standard` | 55/1/8 | 98.2% | 85.9% | 3.91 (p=0.000) | 67.3% |
| `opus` | `cn-budget-direct` vs `cn-frontier-direct` | 33/14/17 | 70.2% | 53.1% | 1.21 (p=0.005) | 45.6% |
| `opus` | `src10@argon` vs `cn-budget-direct` | 43/10/11 | 81.1% | 78.1% | 1.52 (p=0.000) | 58.5% |
| `opus` | `src10@argon` vs `cn-frontier-direct` | 47/4/13 | 92.2% | 73.4% | 4.72 (p=0.001) | 39.6% |
| `opus` | `src10@argon` vs `v42@standard` | 46/5/13 | 90.2% | 71.9% | 2.16 (p=0.000) | 62.5% |
| `opus` | `src10@opus` vs `cn-budget-direct` | 33/17/14 | 66.0% | 56.2% | 0.62 (p=0.044) | 62.2% |
| `opus` | `src10@opus` vs `cn-frontier-direct` | 42/12/10 | 77.8% | 70.3% | 2.44 (p=0.000) | 49.0% |
| `opus` | `src10@opus` vs `v42@standard` | 30/14/20 | 68.2% | 56.2% | 0.32 (p=0.445) | 61.4% |
| `opus` | `v42@standard` vs `cn-budget-direct` | 15/34/15 | 30.6% | 59.4% | -0.73 (p=0.026) | 56.5% |
| `opus` | `v42@standard` vs `cn-frontier-direct` | 22/25/17 | 46.8% | 65.6% | 0.22 (p=0.650) | 54.4% |


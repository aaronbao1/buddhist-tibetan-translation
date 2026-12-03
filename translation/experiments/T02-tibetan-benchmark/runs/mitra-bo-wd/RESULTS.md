# T02 Benchmark Results — `mitra-bo-wd`

## 1. Cost, Calls & Efficiency Pareto

| Arm | n | Avg Calls | Opus Calls | Avg Sec | Avg Words | Words/Syl | Cost (Nov26) | Cost (Dec26) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `0shot@argon` | 64 | 1.00 | 0.00 | 6.29 | 86.7 | 0.989 | $0.1298 | $0.2596 |
| `0shot@flash` | 64 | 1.00 | 0.00 | 26.28 | 83.9 | 0.944 | $0.6866 | $1.3731 |
| `0shot@opus` | 64 | 1.00 | 1.00 | 6.38 | 87.6 | 0.990 | $0.0000 | $0.0000 |
| `0shot@sonnet` | 64 | 1.00 | 0.00 | 3.74 | 90.6 | 1.035 | $0.0000 | $0.0000 |
| `baseline@dm` | 64 | 1.00 | 0.00 | 4.40 | 89.5 | 1.021 | $0.0000 | $0.0000 |
| `cn-budget-direct` | 64 | 3.09 | 0.00 | 8.54 | 89.9 | 1.043 | $1.6121 | $3.2242 |
| `cn-frontier-direct` | 64 | 5.00 | 3.00 | 54.48 | 84.1 | 0.954 | $1.2577 | $2.5153 |
| `src10@argon` | 64 | 1.00 | 0.00 | 6.34 | 86.1 | 0.985 | $0.1763 | $0.3527 |
| `src10@opus` | 64 | 1.00 | 1.00 | 5.57 | 86.8 | 0.984 | $0.0000 | $0.0000 |
| `v42@standard` | 64 | 5.14 | 4.17 | 163.67 | 90.7 | 1.024 | $2.5264 | $5.0528 |

## 2. Pointwise Judge Scores (Work-Clustered 95% CIs)

### `atomic-clause-mqm@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 97.92 [96.09, 99.25] | 2 | 1 | 59 |
| `cn-budget-direct` | 64 | 97.53 [94.25, 99.54] | 9 | 1 | 61 |
| `v42@standard` | 64 | 96.93 [94.05, 98.67] | 1 | 1 | 57 |
| `0shot@flash` | 64 | 96.05 [92.53, 98.36] | 20 | 3 | 56 |
| `src10@argon` | 64 | 94.40 [90.14, 97.06] | 4 | 7 | 49 |
| `0shot@opus` | 64 | 93.87 [90.83, 96.43] | 5 | 5 | 47 |
| `src10@opus` | 64 | 92.97 [88.89, 96.11] | 7 | 6 | 49 |
| `0shot@argon` | 64 | 91.76 [87.91, 95.38] | 4 | 8 | 45 |
| `baseline@dm` | 64 | 91.74 [88.65, 94.54] | 5 | 7 | 40 |
| `0shot@sonnet` | 64 | 71.35 [65.78, 76.52] | 35 | 38 | 13 |

### `atomic-clause-mqm@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 92.45 [90.62, 94.22] | 0 | 4 | 38 |
| `v42@standard` | 64 | 88.08 [84.34, 90.94] | 5 | 13 | 30 |
| `0shot@opus` | 63 | 84.86 [81.60, 88.11] | 6 | 10 | 19 |
| `cn-budget-direct` | 64 | 84.33 [79.98, 87.84] | 19 | 12 | 23 |
| `src10@opus` | 64 | 83.21 [79.25, 86.70] | 10 | 18 | 19 |
| `0shot@flash` | 64 | 81.45 [76.63, 85.18] | 28 | 20 | 14 |
| `0shot@argon` | 64 | 77.02 [71.69, 81.75] | 17 | 22 | 10 |
| `src10@argon` | 64 | 75.07 [70.28, 79.15] | 21 | 29 | 9 |
| `baseline@dm` | 64 | 73.05 [67.56, 77.80] | 31 | 28 | 12 |
| `0shot@sonnet` | 64 | 58.17 [52.76, 63.20] | 57 | 46 | 1 |

### `bdrc@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 95.22 [94.19, 95.97] | 3 | 1 | 45 |
| `v42@standard` | 64 | 95.22 [94.38, 95.97] | 2 | 1 | 42 |
| `cn-budget-direct` | 64 | 94.70 [91.58, 96.58] | 4 | 1 | 56 |
| `0shot@argon` | 64 | 94.19 [92.94, 95.36] | 7 | 2 | 40 |
| `0shot@flash` | 64 | 94.17 [90.69, 96.16] | 3 | 1 | 46 |
| `baseline@dm` | 64 | 93.77 [92.97, 94.50] | 3 | 0 | 26 |
| `src10@opus` | 64 | 93.75 [92.86, 94.56] | 6 | 1 | 32 |
| `src10@argon` | 64 | 93.64 [92.25, 94.86] | 9 | 2 | 35 |
| `0shot@opus` | 64 | 93.16 [91.56, 94.47] | 7 | 3 | 34 |
| `0shot@sonnet` | 64 | 85.58 [83.17, 87.70] | 35 | 13 | 7 |

### `bdrc@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 85.70 [84.62, 86.70] | 3 | 5 | 3 |
| `v42@standard` | 64 | 85.50 [84.59, 86.36] | 4 | 4 | 1 |
| `0shot@opus` | 64 | 84.91 [83.64, 86.06] | 8 | 4 | 1 |
| `src10@opus` | 64 | 84.11 [82.70, 85.48] | 10 | 8 | 3 |
| `cn-budget-direct` | 64 | 82.89 [79.64, 85.38] | 14 | 7 | 2 |
| `0shot@flash` | 64 | 82.88 [79.72, 84.69] | 6 | 5 | 2 |
| `baseline@dm` | 64 | 82.84 [81.53, 84.05] | 13 | 8 | 1 |
| `0shot@argon` | 64 | 82.61 [80.86, 84.12] | 13 | 12 | 0 |
| `src10@argon` | 64 | 81.20 [79.48, 82.88] | 19 | 14 | 0 |
| `0shot@sonnet` | 64 | 74.91 [72.08, 77.45] | 45 | 30 | 0 |

### `evidence-armed-judge@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `v42@standard` | 64 | 98.70 [97.50, 99.31] | 3 | 1 | 62 |
| `cn-frontier-direct` | 64 | 97.69 [95.63, 99.36] | 4 | 3 | 61 |
| `0shot@flash` | 64 | 97.34 [94.06, 99.17] | 24 | 1 | 61 |
| `cn-budget-direct` | 64 | 97.26 [93.80, 99.22] | 13 | 1 | 60 |
| `src10@argon` | 64 | 96.66 [94.41, 98.28] | 5 | 3 | 55 |
| `0shot@opus` | 64 | 95.92 [93.04, 98.19] | 3 | 4 | 56 |
| `0shot@argon` | 64 | 95.84 [93.01, 98.08] | 4 | 4 | 55 |
| `src10@opus` | 64 | 95.73 [92.73, 97.95] | 5 | 4 | 56 |
| `baseline@dm` | 64 | 95.49 [93.09, 97.39] | 6 | 4 | 52 |
| `0shot@sonnet` | 64 | 76.94 [70.41, 83.24] | 55 | 25 | 26 |

### `evidence-armed-judge@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 91.50 [88.84, 93.50] | 2 | 6 | 38 |
| `v42@standard` | 64 | 90.23 [86.78, 92.80] | 7 | 7 | 37 |
| `0shot@opus` | 64 | 85.37 [81.31, 88.48] | 10 | 11 | 24 |
| `src10@opus` | 64 | 84.86 [80.83, 88.13] | 13 | 20 | 29 |
| `cn-budget-direct` | 64 | 83.55 [78.95, 87.49] | 32 | 13 | 27 |
| `0shot@flash` | 64 | 82.80 [78.50, 86.69] | 49 | 16 | 21 |
| `src10@argon` | 64 | 82.51 [78.40, 86.10] | 18 | 19 | 18 |
| `0shot@argon` | 64 | 81.24 [77.06, 85.24] | 19 | 22 | 21 |
| `baseline@dm` | 64 | 75.09 [71.04, 79.70] | 35 | 30 | 18 |
| `0shot@sonnet` | 64 | 64.18 [59.53, 69.29] | 66 | 49 | 6 |

### `strict-bdrc-v2@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 97.64 [96.95, 98.14] | 1 | 0 | 59 |
| `cn-budget-direct` | 64 | 97.03 [94.09, 98.56] | 3 | 1 | 62 |
| `v42@standard` | 64 | 96.80 [94.77, 97.86] | 1 | 1 | 54 |
| `src10@opus` | 64 | 95.78 [94.45, 96.72] | 4 | 1 | 46 |
| `0shot@flash` | 64 | 95.33 [92.22, 97.05] | 5 | 1 | 49 |
| `0shot@opus` | 64 | 95.23 [94.06, 96.28] | 6 | 1 | 42 |
| `baseline@dm` | 64 | 95.22 [94.02, 96.14] | 5 | 1 | 43 |
| `src10@argon` | 64 | 95.12 [93.12, 96.56] | 2 | 1 | 45 |
| `0shot@argon` | 64 | 94.00 [91.98, 95.83] | 7 | 3 | 41 |
| `0shot@sonnet` | 64 | 85.23 [83.00, 87.08] | 35 | 14 | 7 |

### `strict-bdrc-v2@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 64 | 91.14 [90.27, 91.83] | 1 | 1 | 38 |
| `v42@standard` | 64 | 90.12 [89.19, 90.94] | 2 | 1 | 30 |
| `src10@opus` | 64 | 88.58 [86.69, 89.89] | 6 | 5 | 23 |
| `cn-budget-direct` | 64 | 88.06 [84.78, 90.22] | 7 | 3 | 25 |
| `0shot@opus` | 64 | 88.00 [86.44, 89.45] | 7 | 6 | 18 |
| `0shot@flash` | 64 | 86.12 [82.94, 88.36] | 8 | 6 | 15 |
| `src10@argon` | 64 | 85.98 [84.22, 87.45] | 13 | 9 | 13 |
| `0shot@argon` | 64 | 85.78 [84.08, 87.39] | 15 | 12 | 12 |
| `baseline@dm` | 64 | 85.36 [83.59, 86.92] | 12 | 10 | 10 |
| `0shot@sonnet` | 64 | 77.14 [74.23, 79.70] | 48 | 33 | 0 |

## 3. Multi-Family Bradley-Terry Elo Arena

| Rank | Arm | Pooled Elo (95% CI) | Win Rate | Games |
|---:|---|---:|---:|---:|
| 1 | `v42@standard` | 1648.8 [1621.3, 1681.4] | 71.8% | 960 |
| 2 | `cn-frontier-direct` | 1629.9 [1605.9, 1657.9] | 69.2% | 960 |
| 3 | `cn-budget-direct` | 1567.6 [1535.8, 1605.2] | 60.2% | 960 |
| 4 | `src10@opus` | 1458.3 [1428.0, 1486.8] | 38.9% | 768 |
| 5 | `src10@argon` | 1374.8 [1335.9, 1407.8] | 20.1% | 576 |
| 6 | `baseline@dm` | 1320.5 [1268.7, 1359.1] | 19.5% | 768 |

## 4. Pairwise Head-to-Head & Length Control (`β₀`)

| Judge | Pair (A vs B) | W_B / W_A / T | B Win% (Decided) | Order Cons. | `β₀` (p) | Longer Win% |
|---|---|---:|---:|---:|---:|---:|
| `argon` | `baseline@dm` vs `cn-budget-direct` | 52/5/7 | 91.2% | 87.5% | 2.49 (p=0.000) | 50.9% |
| `argon` | `baseline@dm` vs `cn-frontier-direct` | 53/5/6 | 91.4% | 89.1% | 3.14 (p=0.000) | 29.1% |
| `argon` | `baseline@dm` vs `src10@opus` | 34/16/14 | 68.0% | 76.6% | 0.82 (p=0.015) | 46.9% |
| `argon` | `baseline@dm` vs `v42@standard` | 53/6/5 | 89.8% | 87.5% | 2.59 (p=0.000) | 64.1% |
| `argon` | `cn-budget-direct` vs `cn-frontier-direct` | 18/32/14 | 36.0% | 60.9% | -1.04 (p=0.013) | 48.9% |
| `argon` | `src10@argon` vs `cn-budget-direct` | 49/7/8 | 87.5% | 81.2% | 2.05 (p=0.000) | 66.7% |
| `argon` | `src10@argon` vs `cn-frontier-direct` | 38/14/12 | 73.1% | 78.1% | 1.07 (p=0.002) | 39.2% |
| `argon` | `src10@argon` vs `v42@standard` | 43/12/9 | 78.2% | 81.2% | 1.16 (p=0.001) | 61.1% |
| `argon` | `src10@opus` vs `cn-budget-direct` | 53/5/6 | 91.4% | 87.5% | 2.81 (p=0.000) | 52.7% |
| `argon` | `src10@opus` vs `cn-frontier-direct` | 46/6/12 | 88.5% | 82.8% | 2.01 (p=0.000) | 36.7% |
| `argon` | `src10@opus` vs `v42@standard` | 47/6/11 | 88.7% | 78.1% | 2.01 (p=0.000) | 66.0% |
| `argon` | `v42@standard` vs `cn-budget-direct` | 30/23/11 | 56.6% | 76.6% | 0.27 (p=0.330) | 63.3% |
| `argon` | `v42@standard` vs `cn-frontier-direct` | 26/24/14 | 52.0% | 67.2% | 0.29 (p=0.478) | 48.9% |
| `gpt54` | `baseline@dm` vs `cn-budget-direct` | 44/11/9 | 80.0% | 85.9% | 1.43 (p=0.000) | 54.9% |
| `gpt54` | `baseline@dm` vs `cn-frontier-direct` | 47/7/10 | 87.0% | 81.2% | 2.33 (p=0.000) | 28.8% |
| `gpt54` | `baseline@dm` vs `src10@opus` | 34/11/19 | 75.6% | 68.8% | 1.06 (p=0.003) | 37.8% |
| `gpt54` | `baseline@dm` vs `v42@standard` | 49/7/8 | 87.5% | 85.9% | 1.95 (p=0.000) | 54.0% |
| `gpt54` | `cn-budget-direct` vs `cn-frontier-direct` | 39/10/15 | 79.6% | 73.4% | 1.32 (p=0.001) | 40.4% |
| `gpt54` | `src10@argon` vs `cn-budget-direct` | 45/11/8 | 80.4% | 89.1% | 1.62 (p=0.000) | 55.8% |
| `gpt54` | `src10@argon` vs `cn-frontier-direct` | 46/10/8 | 82.1% | 84.4% | 1.56 (p=0.000) | 40.0% |
| `gpt54` | `src10@argon` vs `v42@standard` | 51/6/7 | 89.5% | 89.1% | 1.98 (p=0.000) | 65.5% |
| `gpt54` | `src10@opus` vs `cn-budget-direct` | 26/25/13 | 51.0% | 76.6% | 0.11 (p=0.696) | 50.0% |
| `gpt54` | `src10@opus` vs `cn-frontier-direct` | 34/16/14 | 68.0% | 78.1% | 0.89 (p=0.008) | 46.8% |
| `gpt54` | `src10@opus` vs `v42@standard` | 36/16/12 | 69.2% | 76.6% | 0.75 (p=0.018) | 66.0% |
| `gpt54` | `v42@standard` vs `cn-budget-direct` | 15/37/12 | 28.8% | 79.7% | -0.90 (p=0.003) | 65.3% |
| `gpt54` | `v42@standard` vs `cn-frontier-direct` | 19/28/17 | 40.4% | 70.3% | 0.04 (p=0.923) | 62.2% |
| `opus` | `baseline@dm` vs `cn-budget-direct` | 47/9/8 | 83.9% | 79.7% | 1.68 (p=0.000) | 59.6% |
| `opus` | `baseline@dm` vs `cn-frontier-direct` | 54/3/7 | 94.7% | 81.2% | 3.48 (p=0.000) | 27.3% |
| `opus` | `baseline@dm` vs `src10@opus` | 41/11/12 | 78.8% | 73.4% | 1.34 (p=0.000) | 46.2% |
| `opus` | `baseline@dm` vs `v42@standard` | 56/4/4 | 93.3% | 89.1% | 2.84 (p=0.000) | 57.4% |
| `opus` | `cn-budget-direct` vs `cn-frontier-direct` | 37/11/16 | 77.1% | 64.1% | 1.22 (p=0.001) | 42.5% |
| `opus` | `src10@argon` vs `cn-budget-direct` | 42/10/12 | 80.8% | 75.0% | 1.54 (p=0.000) | 64.6% |
| `opus` | `src10@argon` vs `cn-frontier-direct` | 56/3/5 | 94.9% | 87.5% | 2.92 (p=0.000) | 37.9% |
| `opus` | `src10@argon` vs `v42@standard` | 52/5/7 | 91.2% | 82.8% | 2.24 (p=0.000) | 64.3% |
| `opus` | `src10@opus` vs `cn-budget-direct` | 24/18/22 | 57.1% | 60.9% | 0.31 (p=0.335) | 70.0% |
| `opus` | `src10@opus` vs `cn-frontier-direct` | 43/11/10 | 79.6% | 75.0% | 1.65 (p=0.000) | 32.0% |
| `opus` | `src10@opus` vs `v42@standard` | 43/8/13 | 84.3% | 78.1% | 1.57 (p=0.000) | 73.9% |
| `opus` | `v42@standard` vs `cn-budget-direct` | 11/41/12 | 21.1% | 68.8% | -1.32 (p=0.000) | 62.0% |
| `opus` | `v42@standard` vs `cn-frontier-direct` | 19/26/19 | 42.2% | 57.8% | 0.07 (p=0.876) | 54.8% |

## 5. Reference Metrics (`chrF++`)

| Arm | n | chrF++ |
|---|---:|---:|
| `cn-budget-direct` | 64 | 50.25 |
| `baseline@dm` | 64 | 50.17 |
| `src10@argon` | 64 | 49.98 |
| `0shot@argon` | 64 | 49.45 |
| `src10@opus` | 64 | 49.39 |
| `cn-frontier-direct` | 64 | 49.31 |
| `0shot@opus` | 64 | 48.82 |
| `v42@standard` | 64 | 48.82 |
| `0shot@flash` | 64 | 48.35 |
| `0shot@sonnet` | 64 | 46.82 |


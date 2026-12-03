# T02 Benchmark Results — `bo-hard-v1`

## 1. Cost, Calls & Efficiency Pareto

| Arm | n | Avg Calls | Opus Calls | Avg Sec | Avg Words | Words/Syl | Cost (Nov26) | Cost (Dec26) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline@dm` | 60 | 1.00 | 0.00 | 4.99 | 87.6 | 0.845 | $0.0000 | $0.0000 |
| `cn-budget-direct` | 60 | 3.30 | 0.00 | 9.87 | 89.3 | 0.874 | $1.8240 | $3.6480 |
| `cn-frontier-direct` | 60 | 5.17 | 3.17 | 57.11 | 80.6 | 0.774 | $1.3093 | $2.6186 |
| `src10@argon` | 60 | 1.00 | 0.00 | 6.48 | 85.2 | 0.822 | $0.1846 | $0.3692 |
| `src10@flash` | 60 | 1.00 | 0.00 | 29.50 | 87.9 | 0.841 | $0.9107 | $1.8214 |
| `src10@opus` | 60 | 1.00 | 1.00 | 6.29 | 85.0 | 0.823 | $0.0000 | $0.0000 |
| `src10@sonnet` | 60 | 1.00 | 0.00 | 3.12 | 87.5 | 0.850 | $0.0000 | $0.0000 |
| `v42@standard` | 60 | 5.48 | 4.48 | 193.48 | 88.0 | 0.849 | $2.6744 | $5.3489 |
| `v42@with-dm` | 20 | 6.50 | 4.50 | 79.72 | 92.6 | 0.798 | $0.9753 | $1.9506 |

## 2. Pointwise Judge Scores (Work-Clustered 95% CIs)

### `atomic-clause-mqm@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 60 | 98.29 [97.30, 99.12] | 0 | 0 | 54 |
| `v42@with-dm` | 20 | 98.29 [96.47, 99.56] | 0 | 0 | 18 |
| `src10@argon` | 60 | 97.95 [96.31, 99.10] | 1 | 1 | 55 |
| `v42@standard` | 60 | 97.55 [95.58, 99.11] | 1 | 2 | 55 |
| `cn-budget-direct` | 60 | 95.85 [90.75, 99.23] | 24 | 2 | 56 |
| `src10@opus` | 60 | 93.58 [89.96, 96.76] | 6 | 7 | 47 |
| `baseline@dm` | 60 | 90.75 [86.82, 93.72] | 5 | 9 | 34 |
| `src10@flash` | 60 | 90.56 [83.48, 95.98] | 44 | 6 | 47 |
| `src10@sonnet` | 60 | 75.78 [70.58, 81.10] | 24 | 30 | 21 |

### `atomic-clause-mqm@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 60 | 90.78 [87.80, 93.41] | 4 | 7 | 35 |
| `v42@standard` | 60 | 88.44 [85.54, 91.12] | 4 | 13 | 28 |
| `v42@with-dm` | 20 | 87.20 [81.72, 91.93] | 2 | 3 | 8 |
| `src10@opus` | 60 | 84.69 [80.76, 88.30] | 5 | 14 | 20 |
| `cn-budget-direct` | 60 | 82.62 [77.22, 86.61] | 31 | 15 | 19 |
| `src10@argon` | 60 | 79.24 [74.64, 83.55] | 14 | 24 | 16 |
| `src10@flash` | 60 | 76.27 [69.93, 81.70] | 62 | 21 | 15 |
| `baseline@dm` | 60 | 70.36 [65.52, 74.67] | 27 | 35 | 5 |
| `src10@sonnet` | 60 | 65.42 [60.51, 70.55] | 39 | 40 | 5 |

### `bdrc@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `v42@with-dm` | 20 | 96.20 [94.95, 97.20] | 0 | 0 | 14 |
| `src10@argon` | 60 | 95.38 [94.58, 96.03] | 2 | 0 | 39 |
| `cn-frontier-direct` | 60 | 95.02 [94.22, 95.85] | 3 | 0 | 37 |
| `v42@standard` | 60 | 94.82 [93.32, 95.98] | 5 | 1 | 41 |
| `src10@opus` | 60 | 93.93 [92.38, 95.12] | 7 | 1 | 33 |
| `baseline@dm` | 60 | 92.22 [90.47, 93.57] | 10 | 1 | 21 |
| `cn-budget-direct` | 60 | 92.17 [86.77, 95.40] | 7 | 3 | 37 |
| `src10@flash` | 60 | 88.80 [82.10, 93.83] | 9 | 4 | 34 |
| `src10@sonnet` | 60 | 86.65 [84.20, 88.80] | 33 | 11 | 6 |

### `bdrc@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `v42@with-dm` | 20 | 85.10 [83.80, 86.20] | 0 | 0 | 0 |
| `cn-frontier-direct` | 60 | 84.50 [83.03, 85.72] | 5 | 6 | 0 |
| `src10@opus` | 60 | 84.22 [82.83, 85.27] | 6 | 7 | 0 |
| `v42@standard` | 60 | 84.02 [82.60, 85.22] | 7 | 6 | 0 |
| `src10@argon` | 60 | 82.40 [81.10, 83.73] | 11 | 12 | 1 |
| `cn-budget-direct` | 60 | 80.77 [76.62, 83.85] | 18 | 11 | 1 |
| `baseline@dm` | 60 | 80.08 [78.40, 81.85] | 22 | 19 | 0 |
| `src10@flash` | 60 | 78.20 [72.48, 82.35] | 22 | 13 | 0 |
| `src10@sonnet` | 60 | 76.33 [73.80, 78.83] | 39 | 29 | 0 |

### `evidence-armed-judge@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `v42@with-dm` | 20 | 99.36 [99.26, 99.46] | 0 | 0 | 20 |
| `v42@standard` | 60 | 99.11 [98.70, 99.36] | 0 | 0 | 59 |
| `src10@argon` | 60 | 98.52 [97.70, 99.12] | 1 | 0 | 56 |
| `cn-frontier-direct` | 60 | 97.80 [96.68, 98.74] | 2 | 0 | 53 |
| `src10@opus` | 60 | 96.51 [94.39, 98.01] | 5 | 2 | 50 |
| `cn-budget-direct` | 60 | 95.46 [90.14, 98.84] | 30 | 3 | 55 |
| `baseline@dm` | 60 | 92.77 [89.29, 95.59] | 8 | 7 | 43 |
| `src10@flash` | 60 | 91.40 [84.50, 96.70] | 60 | 5 | 51 |
| `src10@sonnet` | 60 | 78.66 [72.89, 84.02] | 39 | 24 | 22 |

### `evidence-armed-judge@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 60 | 90.05 [86.80, 92.74] | 5 | 7 | 35 |
| `v42@standard` | 60 | 88.88 [85.82, 91.94] | 8 | 8 | 30 |
| `v42@with-dm` | 20 | 87.59 [80.50, 93.42] | 4 | 3 | 10 |
| `src10@opus` | 60 | 86.27 [82.48, 90.02] | 11 | 11 | 27 |
| `src10@argon` | 60 | 84.09 [80.39, 87.42] | 13 | 15 | 21 |
| `cn-budget-direct` | 60 | 81.72 [76.62, 85.93] | 41 | 16 | 23 |
| `src10@flash` | 60 | 76.27 [69.37, 81.71] | 79 | 19 | 14 |
| `baseline@dm` | 60 | 71.15 [66.63, 75.84] | 39 | 35 | 10 |
| `src10@sonnet` | 60 | 67.76 [62.70, 72.58] | 53 | 38 | 8 |

### `strict-bdrc-v2@argon`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `v42@with-dm` | 20 | 97.25 [96.20, 98.05] | 0 | 0 | 18 |
| `cn-frontier-direct` | 60 | 97.02 [96.12, 97.78] | 1 | 0 | 49 |
| `v42@standard` | 60 | 96.87 [96.08, 97.52] | 1 | 0 | 49 |
| `src10@argon` | 60 | 96.72 [96.00, 97.40] | 1 | 0 | 47 |
| `src10@opus` | 60 | 96.00 [94.90, 96.88] | 2 | 1 | 44 |
| `cn-budget-direct` | 60 | 95.20 [90.87, 98.08] | 7 | 2 | 55 |
| `baseline@dm` | 60 | 93.22 [91.67, 94.37] | 6 | 2 | 26 |
| `src10@flash` | 60 | 90.68 [84.48, 95.43] | 13 | 4 | 44 |
| `src10@sonnet` | 60 | 86.93 [84.70, 88.80] | 30 | 10 | 9 |

### `strict-bdrc-v2@opus`

| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |
|---|---:|---|---:|---:|---:|
| `cn-frontier-direct` | 60 | 90.73 [89.52, 91.83] | 3 | 3 | 35 |
| `v42@standard` | 60 | 90.17 [89.18, 91.08] | 2 | 2 | 29 |
| `v42@with-dm` | 20 | 90.05 [88.90, 91.20] | 0 | 0 | 7 |
| `src10@opus` | 60 | 89.65 [88.47, 90.68] | 3 | 3 | 23 |
| `src10@argon` | 60 | 87.43 [86.18, 88.62] | 7 | 6 | 14 |
| `cn-budget-direct` | 60 | 86.45 [82.78, 89.07] | 12 | 5 | 19 |
| `baseline@dm` | 60 | 83.62 [82.13, 85.20] | 18 | 15 | 3 |
| `src10@flash` | 60 | 82.18 [76.45, 86.52] | 22 | 8 | 8 |
| `src10@sonnet` | 60 | 80.97 [78.92, 83.07] | 27 | 21 | 5 |

## 3. Multi-Family Bradley-Terry Elo Arena

| Rank | Arm | Pooled Elo (95% CI) | Win Rate | Games |
|---:|---|---:|---:|---:|
| 1 | `cn-frontier-direct` | 1590.0 [1559.2, 1620.8] | 64.1% | 900 |
| 2 | `v42@standard` | 1578.2 [1547.3, 1608.6] | 62.2% | 960 |
| 3 | `cn-budget-direct` | 1567.2 [1529.4, 1601.5] | 60.6% | 900 |
| 4 | `v42@with-dm` | 1501.7 [1431.2, 1565.2] | 39.2% | 60 |
| 5 | `src10@opus` | 1498.7 [1462.6, 1534.4] | 47.3% | 720 |
| 6 | `src10@argon` | 1438.3 [1402.2, 1472.5] | 30.8% | 540 |
| 7 | `baseline@dm` | 1325.9 [1287.1, 1362.4] | 20.9% | 720 |

## 4. Pairwise Head-to-Head & Length Control (`β₀`)

| Judge | Pair (A vs B) | W_B / W_A / T | B Win% (Decided) | Order Cons. | `β₀` (p) | Longer Win% |
|---|---|---:|---:|---:|---:|---:|
| `argon` | `baseline@dm` vs `cn-budget-direct` | 51/4/5 | 92.7% | 90.0% | 2.83 (p=0.000) | 47.1% |
| `argon` | `baseline@dm` vs `cn-frontier-direct` | 46/5/9 | 90.2% | 81.7% | 1.79 (p=0.002) | 18.0% |
| `argon` | `baseline@dm` vs `src10@opus` | 39/13/8 | 75.0% | 86.7% | 1.13 (p=0.001) | 53.1% |
| `argon` | `baseline@dm` vs `v42@standard` | 45/7/8 | 86.5% | 85.0% | 1.86 (p=0.000) | 53.1% |
| `argon` | `cn-budget-direct` vs `cn-frontier-direct` | 14/39/7 | 26.4% | 81.7% | -1.30 (p=0.000) | 73.5% |
| `argon` | `src10@argon` vs `cn-budget-direct` | 44/8/8 | 84.6% | 76.7% | 2.13 (p=0.000) | 49.0% |
| `argon` | `src10@argon` vs `cn-frontier-direct` | 34/16/10 | 68.0% | 75.0% | 0.65 (p=0.056) | 37.0% |
| `argon` | `src10@argon` vs `v42@standard` | 26/14/20 | 65.0% | 63.3% | 0.46 (p=0.204) | 59.0% |
| `argon` | `src10@opus` vs `cn-budget-direct` | 47/6/7 | 88.7% | 81.7% | 2.41 (p=0.000) | 57.7% |
| `argon` | `src10@opus` vs `cn-frontier-direct` | 38/13/9 | 74.5% | 81.7% | 1.05 (p=0.008) | 37.0% |
| `argon` | `src10@opus` vs `v42@standard` | 39/15/6 | 72.2% | 83.3% | 0.96 (p=0.003) | 60.0% |
| `argon` | `v42@standard` vs `cn-budget-direct` | 30/13/17 | 69.8% | 68.3% | 0.88 (p=0.010) | 50.0% |
| `argon` | `v42@standard` vs `cn-frontier-direct` | 21/27/12 | 43.8% | 66.7% | -0.57 (p=0.204) | 55.3% |
| `argon` | `v42@standard` vs `v42@with-dm` | 6/9/5 | 40.0% | 80.0% | -0.42 (p=0.435) | 50.0% |
| `gpt54` | `baseline@dm` vs `cn-budget-direct` | 32/19/9 | 62.7% | 85.0% | 0.68 (p=0.036) | 38.3% |
| `gpt54` | `baseline@dm` vs `cn-frontier-direct` | 39/12/9 | 76.5% | 83.3% | 0.89 (p=0.025) | 29.4% |
| `gpt54` | `baseline@dm` vs `src10@opus` | 37/14/9 | 72.5% | 83.3% | 0.97 (p=0.002) | 55.1% |
| `gpt54` | `baseline@dm` vs `v42@standard` | 35/17/8 | 67.3% | 85.0% | 0.80 (p=0.011) | 46.9% |
| `gpt54` | `cn-budget-direct` vs `cn-frontier-direct` | 27/16/17 | 62.8% | 65.0% | 0.45 (p=0.190) | 51.3% |
| `gpt54` | `src10@argon` vs `cn-budget-direct` | 32/22/6 | 59.3% | 78.3% | 0.46 (p=0.110) | 54.7% |
| `gpt54` | `src10@argon` vs `cn-frontier-direct` | 39/14/7 | 73.6% | 86.7% | 1.16 (p=0.002) | 48.0% |
| `gpt54` | `src10@argon` vs `v42@standard` | 28/18/14 | 60.9% | 75.0% | 0.34 (p=0.290) | 57.1% |
| `gpt54` | `src10@opus` vs `cn-budget-direct` | 23/26/11 | 46.9% | 76.7% | -0.05 (p=0.860) | 54.2% |
| `gpt54` | `src10@opus` vs `cn-frontier-direct` | 28/21/11 | 57.1% | 83.3% | 0.62 (p=0.132) | 54.5% |
| `gpt54` | `src10@opus` vs `v42@standard` | 24/24/12 | 50.0% | 78.3% | -0.10 (p=0.741) | 61.4% |
| `gpt54` | `v42@standard` vs `cn-budget-direct` | 16/27/17 | 37.2% | 71.7% | -0.51 (p=0.108) | 45.0% |
| `gpt54` | `v42@standard` vs `cn-frontier-direct` | 25/22/13 | 53.2% | 75.0% | 0.60 (p=0.205) | 55.6% |
| `gpt54` | `v42@standard` vs `v42@with-dm` | 4/9/7 | 30.8% | 50.0% | -1.57 (p=0.058) | 45.5% |
| `opus` | `baseline@dm` vs `cn-budget-direct` | 45/4/11 | 91.8% | 83.3% | 3.01 (p=0.000) | 46.8% |
| `opus` | `baseline@dm` vs `cn-frontier-direct` | 51/2/7 | 96.2% | 86.7% | 3.34 (p=0.000) | 25.0% |
| `opus` | `baseline@dm` vs `src10@opus` | 48/5/7 | 90.6% | 85.0% | 2.37 (p=0.000) | 56.0% |
| `opus` | `baseline@dm` vs `v42@standard` | 53/0/7 | 100.0% | 81.7% | 8.71 (p=0.391) | 52.9% |
| `opus` | `cn-budget-direct` vs `cn-frontier-direct` | 31/15/14 | 67.4% | 71.7% | 0.70 (p=0.043) | 50.0% |
| `opus` | `src10@argon` vs `cn-budget-direct` | 34/15/11 | 69.4% | 68.3% | 0.96 (p=0.004) | 53.1% |
| `opus` | `src10@argon` vs `cn-frontier-direct` | 45/6/9 | 88.2% | 71.7% | 2.05 (p=0.000) | 37.5% |
| `opus` | `src10@argon` vs `v42@standard` | 42/4/14 | 91.3% | 70.0% | 2.39 (p=0.000) | 63.6% |
| `opus` | `src10@opus` vs `cn-budget-direct` | 22/24/14 | 47.8% | 63.3% | -0.07 (p=0.805) | 62.2% |
| `opus` | `src10@opus` vs `cn-frontier-direct` | 32/13/15 | 71.1% | 70.0% | 0.81 (p=0.067) | 37.5% |
| `opus` | `src10@opus` vs `v42@standard` | 34/14/12 | 70.8% | 70.0% | 0.79 (p=0.025) | 61.4% |
| `opus` | `v42@standard` vs `cn-budget-direct` | 13/29/18 | 30.9% | 61.7% | -0.80 (p=0.017) | 40.5% |
| `opus` | `v42@standard` vs `cn-frontier-direct` | 26/21/13 | 55.3% | 61.7% | 1.00 (p=0.045) | 54.5% |
| `opus` | `v42@standard` vs `v42@with-dm` | 4/9/7 | 30.8% | 85.0% | -0.88 (p=0.165) | 45.5% |


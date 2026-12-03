# T02 — Classical Tibetan Buddhist Translation Benchmark: Cross-Split Results

Side-by-side empirical comparison of **Arm A** (Base Chunk-Level Baselines), **Arm B** (Faithful Tibetan v4.2 Workflow System), and **Arm C** (Direct Port of Chinese `E23-v2-RevF` Frontier & `E23-Argon-Guard` Opus-Free Systems to Classical Tibetan) across three work-disjoint benchmarks plus an end-to-end full-document `.docx` showcase.

## 1. Cross-Split Master Results (Quality, Error Elimination & 3-Family BT Elo)

### `bo-hard-v1`

| Arm | `strict-bdrc-v2` (Opus / Argon) | `evidence-armed` (Opus / Argon) | `atomic-mqm` (Opus / Argon) | Legacy `bdrc` (Opus / Argon) | Maj Err (O/A) | `<80` (O/A) | Pooled Elo (O / A / G5.4) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `baseline@dm` | 83.62 / 93.22 | 71.15 / 92.77 | 70.36 / 90.75 | 80.08 / 92.22 | 18 / 6 | 15 / 2 | **1325.9** (1224/1285/1420) |
| `src10@flash` | 82.18 / 90.68 | 76.27 / 91.40 | 76.27 / 90.56 | 78.20 / 88.80 | 22 / 13 | 8 / 4 | — |
| `src10@sonnet` | 80.97 / 86.93 | 67.76 / 78.66 | 65.42 / 75.78 | 76.33 / 86.65 | 27 / 30 | 21 / 10 | — |
| `src10@argon` | 87.43 / 96.72 | 84.09 / 98.52 | 79.24 / 97.95 | 82.40 / 95.38 | 7 / 1 | 6 / 0 | **1438.3** (1394/1467/1454) |
| `src10@opus` | 89.65 / 96.00 | 86.27 / 96.51 | 84.69 / 93.58 | 84.22 / 93.93 | 3 / 2 | 3 / 1 | **1498.7** (1530/1420/1540) |
| `v42@standard` | 90.17 / 96.87 | 88.88 / 99.11 | 88.44 / 97.55 | 84.02 / 94.82 | 2 / 1 | 2 / 0 | **1578.2** (1637/1567/1543) |
| `v42@with-dm` | 90.05 / 97.25 | 87.59 / 99.36 | 87.20 / 98.29 | 85.10 / 96.20 | 0 / 0 | 0 / 0 | **1501.7** (1544/1514/1458) |
| `cn-budget-direct` | 86.45 / 95.20 | 81.72 / 95.46 | 82.62 / 95.85 | 80.77 / 92.17 | 12 / 7 | 5 / 2 | **1567.2** (1527/1690/1505) |
| `cn-frontier-direct` | 90.73 / 97.02 | 90.05 / 97.80 | 90.78 / 98.29 | 84.50 / 95.02 | 3 / 1 | 3 / 0 | **1590.0** (1644/1556/1580) |

> **3-Family Arena Audit (`bo-hard-v1`):** `claude__vs__gemini`: r=0.738, ρ=0.536, conc=76.2% · `claude__vs__openai`: r=0.856, ρ=0.893, conc=75.0% · `gemini__vs__openai`: r=0.524, ρ=0.571, conc=62.6% · Dual SPI=+27.33 pp · Δ_anchor(claude)=+13.33 pp · Δ_anchor(gemini)=+20.42 pp

### `mitra-bo-wd`

| Arm | `strict-bdrc-v2` (Opus / Argon) | `evidence-armed` (Opus / Argon) | `atomic-mqm` (Opus / Argon) | Legacy `bdrc` (Opus / Argon) | Maj Err (O/A) | `<80` (O/A) | Pooled Elo (O / A / G5.4) | chrF++ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline@dm` | 85.36 / 95.22 | 75.09 / 95.49 | 73.05 / 91.74 | 82.84 / 93.77 | 12 / 5 | 10 / 1 | **1320.5** (1299/1290/1360) | 50.17 |
| `0shot@flash` | 86.12 / 95.33 | 82.80 / 97.34 | 81.45 / 96.05 | 82.88 / 94.17 | 8 / 5 | 6 / 1 | — | 48.35 |
| `0shot@sonnet` | 77.14 / 85.23 | 64.18 / 76.94 | 58.17 / 71.35 | 74.91 / 85.58 | 48 / 35 | 33 / 14 | — | 46.82 |
| `0shot@argon` | 85.78 / 94.00 | 81.24 / 95.84 | 77.02 / 91.76 | 82.61 / 94.19 | 15 / 7 | 12 / 3 | — | 49.45 |
| `src10@argon` | 85.98 / 95.12 | 82.51 / 96.66 | 75.07 / 94.40 | 81.20 / 93.64 | 13 / 2 | 9 / 1 | **1374.8** (1328/1441/1350) | 49.98 |
| `0shot@opus` | 88.00 / 95.23 | 85.37 / 95.92 | 84.86 / 93.87 | 84.91 / 93.16 | 7 / 6 | 6 / 1 | — | 48.82 |
| `src10@opus` | 88.58 / 95.78 | 84.86 / 95.73 | 83.21 / 92.97 | 84.11 / 93.75 | 6 / 4 | 5 / 1 | **1458.3** (1483/1366/1513) | 49.39 |
| `v42@standard` | 90.12 / 96.80 | 90.23 / 98.70 | 88.08 / 96.93 | 85.50 / 95.22 | 2 / 1 | 1 / 1 | **1648.8** (1694/1620/1643) | 48.82 |
| `cn-budget-direct` | 88.06 / 97.03 | 83.55 / 97.26 | 84.33 / 97.53 | 82.89 / 94.70 | 7 / 3 | 3 / 1 | **1567.6** (1522/1675/1518) | 50.25 |
| `cn-frontier-direct` | 91.14 / 97.64 | 91.50 / 97.69 | 92.45 / 97.92 | 85.70 / 95.22 | 1 / 1 | 1 / 0 | **1629.9** (1674/1608/1617) | 49.31 |

> **3-Family Arena Audit (`mitra-bo-wd`):** `claude__vs__gemini`: r=0.772, ρ=0.771, conc=77.4% · `claude__vs__openai`: r=0.991, ρ=0.943, conc=82.2% · `gemini__vs__openai`: r=0.717, ρ=0.657, conc=69.3% · Dual SPI=+25.62 pp · Δ_anchor(claude)=+4.59 pp · Δ_anchor(gemini)=+20.70 pp

### `bo-gen-v1-core64`

| Arm | `strict-bdrc-v2` (Opus / Argon) | `evidence-armed` (Opus / Argon) | `atomic-mqm` (Opus / Argon) | Legacy `bdrc` (Opus / Argon) | Maj Err (O/A) | `<80` (O/A) | Pooled Elo (O / A / G5.4) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `baseline@dm` | 84.05 / 93.42 | 71.63 / 93.24 | 70.10 / 90.86 | 81.41 / 93.08 | 21 / 8 | 15 / 3 | **1349.1** (1289/1284/1437) |
| `src10@flash` | 78.31 / 86.47 | 70.21 / 86.42 | 68.20 / 85.50 | 73.39 / 82.81 | 39 / 26 | 11 / 8 | — |
| `src10@sonnet` | 78.39 / 86.09 | 63.80 / 80.19 | 59.78 / 76.18 | 73.17 / 85.77 | 46 / 32 | 31 / 11 | — |
| `src10@argon` | 85.11 / 95.17 | 77.22 / 95.64 | 75.24 / 92.67 | 81.78 / 93.30 | 17 / 6 | 12 / 1 | **1375.9** (1366/1397/1372) |
| `src10@opus` | 89.30 / 95.19 | 84.65 / 95.58 | 83.27 / 96.56 | 83.83 / 93.28 | 1 / 4 | 2 / 1 | **1495.6** (1506/1426/1543) |
| `v42@standard` | 89.22 / 96.88 | 86.12 / 99.28 | 87.06 / 97.49 | 84.92 / 94.86 | 2 / 0 | 3 / 0 | **1608.1** (1644/1635/1559) |
| `cn-budget-direct` | 88.47 / 97.64 | 81.58 / 98.69 | 84.21 / 97.37 | 83.50 / 95.00 | 6 / 2 | 7 / 0 | **1584.6** (1550/1690/1534) |
| `cn-frontier-direct` | 90.48 / 97.38 | 89.65 / 98.68 | 88.35 / 97.78 | 84.97 / 95.36 | 5 / 1 | 4 / 0 | **1586.6** (1646/1570/1554) |

> **3-Family Arena Audit (`bo-gen-v1-core64`):** `claude__vs__gemini`: r=0.858, ρ=0.771, conc=80.6% · `claude__vs__openai`: r=0.864, ρ=0.829, conc=77.7% · `gemini__vs__openai`: r=0.691, ρ=0.600, conc=71.2% · Dual SPI=+17.66 pp · Δ_anchor(claude)=+10.94 pp · Δ_anchor(gemini)=+14.84 pp

## 2. Direct Head-to-Head Pairwise Comparisons (Arm B v4.2 vs. Arm C Chinese-Direct vs. Arm A)

| Split | Judge | Pair (`A` vs `B`) | `W_B / W_A / T` | B Win% (Decided) | Order Cons. | `β₀` (p) | Longer Win% |
|---|---|---|---:|---:|---:|---:|---:|
| `bo-hard-v1` | `argon` | `baseline@dm` vs `cn-budget-direct` | 51/4/5 | **92.7%** | 90.0% | +2.83 (p=0.000) | 47.1% |
| `bo-hard-v1` | `argon` | `baseline@dm` vs `cn-frontier-direct` | 46/5/9 | **90.2%** | 81.7% | +1.79 (p=0.002) | 18.0% |
| `bo-hard-v1` | `argon` | `baseline@dm` vs `src10@opus` | 39/13/8 | **75.0%** | 86.7% | +1.13 (p=0.001) | 53.1% |
| `bo-hard-v1` | `argon` | `baseline@dm` vs `v42@standard` | 45/7/8 | **86.5%** | 85.0% | +1.86 (p=0.000) | 53.1% |
| `bo-hard-v1` | `argon` | `cn-budget-direct` vs `cn-frontier-direct` | 14/39/7 | **26.4%** | 81.7% | -1.30 (p=0.000) | 73.5% |
| `bo-hard-v1` | `argon` | `src10@argon` vs `cn-budget-direct` | 44/8/8 | **84.6%** | 76.7% | +2.13 (p=0.000) | 49.0% |
| `bo-hard-v1` | `argon` | `src10@argon` vs `cn-frontier-direct` | 34/16/10 | **68.0%** | 75.0% | +0.65 (p=0.056) | 37.0% |
| `bo-hard-v1` | `argon` | `src10@argon` vs `v42@standard` | 26/14/20 | **65.0%** | 63.3% | +0.46 (p=0.204) | 59.0% |
| `bo-hard-v1` | `argon` | `src10@opus` vs `cn-budget-direct` | 47/6/7 | **88.7%** | 81.7% | +2.41 (p=0.000) | 57.7% |
| `bo-hard-v1` | `argon` | `src10@opus` vs `cn-frontier-direct` | 38/13/9 | **74.5%** | 81.7% | +1.05 (p=0.008) | 37.0% |
| `bo-hard-v1` | `argon` | `src10@opus` vs `v42@standard` | 39/15/6 | **72.2%** | 83.3% | +0.96 (p=0.003) | 60.0% |
| `bo-hard-v1` | `argon` | `v42@standard` vs `cn-budget-direct` | 30/13/17 | **69.8%** | 68.3% | +0.88 (p=0.010) | 50.0% |
| `bo-hard-v1` | `argon` | `v42@standard` vs `cn-frontier-direct` | 21/27/12 | **43.8%** | 66.7% | -0.57 (p=0.204) | 55.3% |
| `bo-hard-v1` | `argon` | `v42@standard` vs `v42@with-dm` | 6/9/5 | **40.0%** | 80.0% | -0.42 (p=0.435) | 50.0% |
| `bo-hard-v1` | `gpt54` | `baseline@dm` vs `cn-budget-direct` | 32/19/9 | **62.7%** | 85.0% | +0.68 (p=0.036) | 38.3% |
| `bo-hard-v1` | `gpt54` | `baseline@dm` vs `cn-frontier-direct` | 39/12/9 | **76.5%** | 83.3% | +0.89 (p=0.025) | 29.4% |
| `bo-hard-v1` | `gpt54` | `baseline@dm` vs `src10@opus` | 37/14/9 | **72.5%** | 83.3% | +0.97 (p=0.002) | 55.1% |
| `bo-hard-v1` | `gpt54` | `baseline@dm` vs `v42@standard` | 35/17/8 | **67.3%** | 85.0% | +0.80 (p=0.011) | 46.9% |
| `bo-hard-v1` | `gpt54` | `cn-budget-direct` vs `cn-frontier-direct` | 27/16/17 | **62.8%** | 65.0% | +0.45 (p=0.190) | 51.3% |
| `bo-hard-v1` | `gpt54` | `src10@argon` vs `cn-budget-direct` | 32/22/6 | **59.3%** | 78.3% | +0.46 (p=0.110) | 54.7% |
| `bo-hard-v1` | `gpt54` | `src10@argon` vs `cn-frontier-direct` | 39/14/7 | **73.6%** | 86.7% | +1.16 (p=0.002) | 48.0% |
| `bo-hard-v1` | `gpt54` | `src10@argon` vs `v42@standard` | 28/18/14 | **60.9%** | 75.0% | +0.34 (p=0.290) | 57.1% |
| `bo-hard-v1` | `gpt54` | `src10@opus` vs `cn-budget-direct` | 23/26/11 | **46.9%** | 76.7% | -0.05 (p=0.860) | 54.2% |
| `bo-hard-v1` | `gpt54` | `src10@opus` vs `cn-frontier-direct` | 28/21/11 | **57.1%** | 83.3% | +0.62 (p=0.132) | 54.5% |
| `bo-hard-v1` | `gpt54` | `src10@opus` vs `v42@standard` | 24/24/12 | **50.0%** | 78.3% | -0.10 (p=0.741) | 61.4% |
| `bo-hard-v1` | `gpt54` | `v42@standard` vs `cn-budget-direct` | 16/27/17 | **37.2%** | 71.7% | -0.51 (p=0.108) | 45.0% |
| `bo-hard-v1` | `gpt54` | `v42@standard` vs `cn-frontier-direct` | 25/22/13 | **53.2%** | 75.0% | +0.60 (p=0.205) | 55.6% |
| `bo-hard-v1` | `gpt54` | `v42@standard` vs `v42@with-dm` | 4/9/7 | **30.8%** | 50.0% | -1.57 (p=0.058) | 45.5% |
| `bo-hard-v1` | `opus` | `baseline@dm` vs `cn-budget-direct` | 45/4/11 | **91.8%** | 83.3% | +3.01 (p=0.000) | 46.8% |
| `bo-hard-v1` | `opus` | `baseline@dm` vs `cn-frontier-direct` | 51/2/7 | **96.2%** | 86.7% | +3.34 (p=0.000) | 25.0% |
| `bo-hard-v1` | `opus` | `baseline@dm` vs `src10@opus` | 48/5/7 | **90.6%** | 85.0% | +2.37 (p=0.000) | 56.0% |
| `bo-hard-v1` | `opus` | `baseline@dm` vs `v42@standard` | 53/0/7 | **100.0%** | 81.7% | +8.71 (p=0.391) | 52.9% |
| `bo-hard-v1` | `opus` | `cn-budget-direct` vs `cn-frontier-direct` | 31/15/14 | **67.4%** | 71.7% | +0.70 (p=0.043) | 50.0% |
| `bo-hard-v1` | `opus` | `src10@argon` vs `cn-budget-direct` | 34/15/11 | **69.4%** | 68.3% | +0.96 (p=0.004) | 53.1% |
| `bo-hard-v1` | `opus` | `src10@argon` vs `cn-frontier-direct` | 45/6/9 | **88.2%** | 71.7% | +2.05 (p=0.000) | 37.5% |
| `bo-hard-v1` | `opus` | `src10@argon` vs `v42@standard` | 42/4/14 | **91.3%** | 70.0% | +2.39 (p=0.000) | 63.6% |
| `bo-hard-v1` | `opus` | `src10@opus` vs `cn-budget-direct` | 22/24/14 | **47.8%** | 63.3% | -0.07 (p=0.805) | 62.2% |
| `bo-hard-v1` | `opus` | `src10@opus` vs `cn-frontier-direct` | 32/13/15 | **71.1%** | 70.0% | +0.81 (p=0.067) | 37.5% |
| `bo-hard-v1` | `opus` | `src10@opus` vs `v42@standard` | 34/14/12 | **70.8%** | 70.0% | +0.79 (p=0.025) | 61.4% |
| `bo-hard-v1` | `opus` | `v42@standard` vs `cn-budget-direct` | 13/29/18 | **30.9%** | 61.7% | -0.80 (p=0.017) | 40.5% |
| `bo-hard-v1` | `opus` | `v42@standard` vs `cn-frontier-direct` | 26/21/13 | **55.3%** | 61.7% | +1.00 (p=0.045) | 54.5% |
| `bo-hard-v1` | `opus` | `v42@standard` vs `v42@with-dm` | 4/9/7 | **30.8%** | 85.0% | -0.88 (p=0.165) | 45.5% |
| `mitra-bo-wd` | `argon` | `baseline@dm` vs `cn-budget-direct` | 52/5/7 | **91.2%** | 87.5% | +2.49 (p=0.000) | 50.9% |
| `mitra-bo-wd` | `argon` | `baseline@dm` vs `cn-frontier-direct` | 53/5/6 | **91.4%** | 89.1% | +3.14 (p=0.000) | 29.1% |
| `mitra-bo-wd` | `argon` | `baseline@dm` vs `src10@opus` | 34/16/14 | **68.0%** | 76.6% | +0.82 (p=0.015) | 46.9% |
| `mitra-bo-wd` | `argon` | `baseline@dm` vs `v42@standard` | 53/6/5 | **89.8%** | 87.5% | +2.59 (p=0.000) | 64.1% |
| `mitra-bo-wd` | `argon` | `cn-budget-direct` vs `cn-frontier-direct` | 18/32/14 | **36.0%** | 60.9% | -1.04 (p=0.013) | 48.9% |
| `mitra-bo-wd` | `argon` | `src10@argon` vs `cn-budget-direct` | 49/7/8 | **87.5%** | 81.2% | +2.05 (p=0.000) | 66.7% |
| `mitra-bo-wd` | `argon` | `src10@argon` vs `cn-frontier-direct` | 38/14/12 | **73.1%** | 78.1% | +1.07 (p=0.002) | 39.2% |
| `mitra-bo-wd` | `argon` | `src10@argon` vs `v42@standard` | 43/12/9 | **78.2%** | 81.2% | +1.16 (p=0.001) | 61.1% |
| `mitra-bo-wd` | `argon` | `src10@opus` vs `cn-budget-direct` | 53/5/6 | **91.4%** | 87.5% | +2.81 (p=0.000) | 52.7% |
| `mitra-bo-wd` | `argon` | `src10@opus` vs `cn-frontier-direct` | 46/6/12 | **88.5%** | 82.8% | +2.01 (p=0.000) | 36.7% |
| `mitra-bo-wd` | `argon` | `src10@opus` vs `v42@standard` | 47/6/11 | **88.7%** | 78.1% | +2.01 (p=0.000) | 66.0% |
| `mitra-bo-wd` | `argon` | `v42@standard` vs `cn-budget-direct` | 30/23/11 | **56.6%** | 76.6% | +0.27 (p=0.330) | 63.3% |
| `mitra-bo-wd` | `argon` | `v42@standard` vs `cn-frontier-direct` | 26/24/14 | **52.0%** | 67.2% | +0.29 (p=0.478) | 48.9% |
| `mitra-bo-wd` | `gpt54` | `baseline@dm` vs `cn-budget-direct` | 44/11/9 | **80.0%** | 85.9% | +1.43 (p=0.000) | 54.9% |
| `mitra-bo-wd` | `gpt54` | `baseline@dm` vs `cn-frontier-direct` | 47/7/10 | **87.0%** | 81.2% | +2.33 (p=0.000) | 28.8% |
| `mitra-bo-wd` | `gpt54` | `baseline@dm` vs `src10@opus` | 34/11/19 | **75.6%** | 68.8% | +1.06 (p=0.003) | 37.8% |
| `mitra-bo-wd` | `gpt54` | `baseline@dm` vs `v42@standard` | 49/7/8 | **87.5%** | 85.9% | +1.95 (p=0.000) | 54.0% |
| `mitra-bo-wd` | `gpt54` | `cn-budget-direct` vs `cn-frontier-direct` | 39/10/15 | **79.6%** | 73.4% | +1.32 (p=0.001) | 40.4% |
| `mitra-bo-wd` | `gpt54` | `src10@argon` vs `cn-budget-direct` | 45/11/8 | **80.4%** | 89.1% | +1.62 (p=0.000) | 55.8% |
| `mitra-bo-wd` | `gpt54` | `src10@argon` vs `cn-frontier-direct` | 46/10/8 | **82.1%** | 84.4% | +1.56 (p=0.000) | 40.0% |
| `mitra-bo-wd` | `gpt54` | `src10@argon` vs `v42@standard` | 51/6/7 | **89.5%** | 89.1% | +1.98 (p=0.000) | 65.5% |
| `mitra-bo-wd` | `gpt54` | `src10@opus` vs `cn-budget-direct` | 26/25/13 | **51.0%** | 76.6% | +0.11 (p=0.696) | 50.0% |
| `mitra-bo-wd` | `gpt54` | `src10@opus` vs `cn-frontier-direct` | 34/16/14 | **68.0%** | 78.1% | +0.89 (p=0.008) | 46.8% |
| `mitra-bo-wd` | `gpt54` | `src10@opus` vs `v42@standard` | 36/16/12 | **69.2%** | 76.6% | +0.75 (p=0.018) | 66.0% |
| `mitra-bo-wd` | `gpt54` | `v42@standard` vs `cn-budget-direct` | 15/37/12 | **28.8%** | 79.7% | -0.90 (p=0.003) | 65.3% |
| `mitra-bo-wd` | `gpt54` | `v42@standard` vs `cn-frontier-direct` | 19/28/17 | **40.4%** | 70.3% | +0.04 (p=0.923) | 62.2% |
| `mitra-bo-wd` | `opus` | `baseline@dm` vs `cn-budget-direct` | 47/9/8 | **83.9%** | 79.7% | +1.68 (p=0.000) | 59.6% |
| `mitra-bo-wd` | `opus` | `baseline@dm` vs `cn-frontier-direct` | 54/3/7 | **94.7%** | 81.2% | +3.48 (p=0.000) | 27.3% |
| `mitra-bo-wd` | `opus` | `baseline@dm` vs `src10@opus` | 41/11/12 | **78.8%** | 73.4% | +1.34 (p=0.000) | 46.2% |
| `mitra-bo-wd` | `opus` | `baseline@dm` vs `v42@standard` | 56/4/4 | **93.3%** | 89.1% | +2.84 (p=0.000) | 57.4% |
| `mitra-bo-wd` | `opus` | `cn-budget-direct` vs `cn-frontier-direct` | 37/11/16 | **77.1%** | 64.1% | +1.22 (p=0.001) | 42.5% |
| `mitra-bo-wd` | `opus` | `src10@argon` vs `cn-budget-direct` | 42/10/12 | **80.8%** | 75.0% | +1.54 (p=0.000) | 64.6% |
| `mitra-bo-wd` | `opus` | `src10@argon` vs `cn-frontier-direct` | 56/3/5 | **94.9%** | 87.5% | +2.92 (p=0.000) | 37.9% |
| `mitra-bo-wd` | `opus` | `src10@argon` vs `v42@standard` | 52/5/7 | **91.2%** | 82.8% | +2.24 (p=0.000) | 64.3% |
| `mitra-bo-wd` | `opus` | `src10@opus` vs `cn-budget-direct` | 24/18/22 | **57.1%** | 60.9% | +0.31 (p=0.335) | 70.0% |
| `mitra-bo-wd` | `opus` | `src10@opus` vs `cn-frontier-direct` | 43/11/10 | **79.6%** | 75.0% | +1.65 (p=0.000) | 32.0% |
| `mitra-bo-wd` | `opus` | `src10@opus` vs `v42@standard` | 43/8/13 | **84.3%** | 78.1% | +1.57 (p=0.000) | 73.9% |
| `mitra-bo-wd` | `opus` | `v42@standard` vs `cn-budget-direct` | 11/41/12 | **21.1%** | 68.8% | -1.32 (p=0.000) | 62.0% |
| `mitra-bo-wd` | `opus` | `v42@standard` vs `cn-frontier-direct` | 19/26/19 | **42.2%** | 57.8% | +0.07 (p=0.876) | 54.8% |
| `bo-gen-v1-core64` | `argon` | `baseline@dm` vs `cn-budget-direct` | 55/4/5 | **93.2%** | 89.1% | +2.63 (p=0.000) | 48.2% |
| `bo-gen-v1-core64` | `argon` | `baseline@dm` vs `cn-frontier-direct` | 47/8/9 | **85.5%** | 82.8% | +2.20 (p=0.000) | 46.2% |
| `bo-gen-v1-core64` | `argon` | `baseline@dm` vs `src10@opus` | 43/11/10 | **79.6%** | 85.9% | +1.40 (p=0.000) | 51.0% |
| `bo-gen-v1-core64` | `argon` | `baseline@dm` vs `v42@standard` | 51/2/11 | **96.2%** | 81.2% | +5.04 (p=0.001) | 66.7% |
| `bo-gen-v1-core64` | `argon` | `cn-budget-direct` vs `cn-frontier-direct` | 12/41/11 | **22.6%** | 75.0% | -0.90 (p=0.016) | 75.0% |
| `bo-gen-v1-core64` | `argon` | `src10@argon` vs `cn-budget-direct` | 49/10/5 | **83.0%** | 82.8% | +1.76 (p=0.000) | 69.5% |
| `bo-gen-v1-core64` | `argon` | `src10@argon` vs `cn-frontier-direct` | 42/9/13 | **82.3%** | 84.4% | +2.10 (p=0.000) | 41.7% |
| `bo-gen-v1-core64` | `argon` | `src10@argon` vs `v42@standard` | 47/7/10 | **87.0%** | 78.1% | +2.24 (p=0.000) | 52.0% |
| `bo-gen-v1-core64` | `argon` | `src10@opus` vs `cn-budget-direct` | 51/8/5 | **86.4%** | 84.4% | +1.89 (p=0.000) | 60.8% |
| `bo-gen-v1-core64` | `argon` | `src10@opus` vs `cn-frontier-direct` | 44/12/8 | **78.6%** | 82.8% | +1.60 (p=0.000) | 42.0% |
| `bo-gen-v1-core64` | `argon` | `src10@opus` vs `v42@standard` | 41/8/15 | **83.7%** | 75.0% | +1.45 (p=0.002) | 66.7% |
| `bo-gen-v1-core64` | `argon` | `v42@standard` vs `cn-budget-direct` | 25/17/22 | **59.5%** | 60.9% | +0.38 (p=0.289) | 43.6% |
| `bo-gen-v1-core64` | `argon` | `v42@standard` vs `cn-frontier-direct` | 20/30/14 | **40.0%** | 64.1% | -0.04 (p=0.939) | 62.5% |
| `bo-gen-v1-core64` | `gpt54` | `baseline@dm` vs `cn-budget-direct` | 31/19/14 | **62.0%** | 76.6% | +0.44 (p=0.144) | 57.5% |
| `bo-gen-v1-core64` | `gpt54` | `baseline@dm` vs `cn-frontier-direct` | 37/13/14 | **74.0%** | 78.1% | +1.52 (p=0.001) | 50.0% |
| `bo-gen-v1-core64` | `gpt54` | `baseline@dm` vs `src10@opus` | 34/16/14 | **68.0%** | 76.6% | +0.77 (p=0.012) | 51.1% |
| `bo-gen-v1-core64` | `gpt54` | `baseline@dm` vs `v42@standard` | 38/13/13 | **74.5%** | 76.6% | +0.95 (p=0.006) | 68.8% |
| `bo-gen-v1-core64` | `gpt54` | `cn-budget-direct` vs `cn-frontier-direct` | 25/23/16 | **52.1%** | 71.9% | +0.19 (p=0.604) | 55.3% |
| `bo-gen-v1-core64` | `gpt54` | `src10@argon` vs `cn-budget-direct` | 45/11/8 | **80.4%** | 79.7% | +1.47 (p=0.000) | 62.5% |
| `bo-gen-v1-core64` | `gpt54` | `src10@argon` vs `cn-frontier-direct` | 40/13/11 | **75.5%** | 78.1% | +1.60 (p=0.000) | 56.0% |
| `bo-gen-v1-core64` | `gpt54` | `src10@argon` vs `v42@standard` | 41/11/12 | **78.8%** | 79.7% | +1.38 (p=0.000) | 62.5% |
| `bo-gen-v1-core64` | `gpt54` | `src10@opus` vs `cn-budget-direct` | 21/26/17 | **44.7%** | 71.9% | -0.12 (p=0.689) | 34.2% |
| `bo-gen-v1-core64` | `gpt54` | `src10@opus` vs `cn-frontier-direct` | 28/25/11 | **52.8%** | 81.2% | +0.14 (p=0.661) | 51.1% |
| `bo-gen-v1-core64` | `gpt54` | `src10@opus` vs `v42@standard` | 24/20/20 | **54.5%** | 68.8% | +0.25 (p=0.505) | 53.5% |
| `bo-gen-v1-core64` | `gpt54` | `v42@standard` vs `cn-budget-direct` | 19/23/22 | **45.2%** | 62.5% | -0.24 (p=0.461) | 44.7% |
| `bo-gen-v1-core64` | `gpt54` | `v42@standard` vs `cn-frontier-direct` | 26/25/13 | **51.0%** | 78.1% | +0.16 (p=0.703) | 46.9% |
| `bo-gen-v1-core64` | `opus` | `baseline@dm` vs `cn-budget-direct` | 46/11/7 | **80.7%** | 82.8% | +1.42 (p=0.000) | 51.8% |
| `bo-gen-v1-core64` | `opus` | `baseline@dm` vs `cn-frontier-direct` | 52/6/6 | **89.7%** | 89.1% | +3.22 (p=0.000) | 40.7% |
| `bo-gen-v1-core64` | `opus` | `baseline@dm` vs `src10@opus` | 47/6/11 | **88.7%** | 76.6% | +2.64 (p=0.000) | 52.9% |
| `bo-gen-v1-core64` | `opus` | `baseline@dm` vs `v42@standard` | 55/1/8 | **98.2%** | 85.9% | +3.91 (p=0.000) | 67.3% |
| `bo-gen-v1-core64` | `opus` | `cn-budget-direct` vs `cn-frontier-direct` | 33/14/17 | **70.2%** | 53.1% | +1.21 (p=0.005) | 45.6% |
| `bo-gen-v1-core64` | `opus` | `src10@argon` vs `cn-budget-direct` | 43/10/11 | **81.1%** | 78.1% | +1.52 (p=0.000) | 58.5% |
| `bo-gen-v1-core64` | `opus` | `src10@argon` vs `cn-frontier-direct` | 47/4/13 | **92.2%** | 73.4% | +4.72 (p=0.001) | 39.6% |
| `bo-gen-v1-core64` | `opus` | `src10@argon` vs `v42@standard` | 46/5/13 | **90.2%** | 71.9% | +2.16 (p=0.000) | 62.5% |
| `bo-gen-v1-core64` | `opus` | `src10@opus` vs `cn-budget-direct` | 33/17/14 | **66.0%** | 56.2% | +0.62 (p=0.044) | 62.2% |
| `bo-gen-v1-core64` | `opus` | `src10@opus` vs `cn-frontier-direct` | 42/12/10 | **77.8%** | 70.3% | +2.44 (p=0.000) | 49.0% |
| `bo-gen-v1-core64` | `opus` | `src10@opus` vs `v42@standard` | 30/14/20 | **68.2%** | 56.2% | +0.32 (p=0.445) | 61.4% |
| `bo-gen-v1-core64` | `opus` | `v42@standard` vs `cn-budget-direct` | 15/34/15 | **30.6%** | 59.4% | -0.73 (p=0.026) | 56.5% |
| `bo-gen-v1-core64` | `opus` | `v42@standard` vs `cn-frontier-direct` | 22/25/17 | **46.8%** | 65.6% | +0.22 (p=0.650) | 54.4% |

## 3. Hard Benchmark Per-Stratum Breakdown (`bo-hard-v1`: `H1`–`H6`)

### `strict-bdrc-v2@opus`

| Hard Stratum | `baseline@dm` | `src10@flash` | `src10@sonnet` | `src10@argon` | `src10@opus` | `v42@standard` | `v42@with-dm` | `cn-budget-direct` | `cn-frontier-direct` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `H1-archaic-imperial` | 84.00 | 79.40 | 81.80 | 87.30 | 90.20 | 89.50 | — | 89.80 | 89.90 |
| `H2-scholastic-debate` | 86.10 | 81.20 | 78.10 | 89.30 | 89.70 | 91.00 | — | 88.60 | 90.60 |
| `H3-variants-apparatus` | 86.20 | 89.00 | 83.10 | 88.00 | 90.60 | 90.40 | 90.10 | 90.10 | 91.70 |
| `H4-esoteric-tantra` | 83.40 | 72.10 | 79.60 | 87.30 | 90.20 | 90.40 | 90.00 | 80.50 | 89.90 |
| `H5-verse-gatha` | 80.50 | 84.40 | 84.30 | 86.00 | 88.80 | 90.20 | — | 81.30 | 90.60 |
| `H6-root-commentary` | 81.50 | 87.00 | 78.90 | 86.70 | 88.40 | 89.50 | — | 88.40 | 91.70 |

### `strict-bdrc-v2@argon`

| Hard Stratum | `baseline@dm` | `src10@flash` | `src10@sonnet` | `src10@argon` | `src10@opus` | `v42@standard` | `v42@with-dm` | `cn-budget-direct` | `cn-frontier-direct` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `H1-archaic-imperial` | 92.30 | 87.70 | 84.80 | 96.00 | 93.80 | 97.10 | — | 97.80 | 96.30 |
| `H2-scholastic-debate` | 93.70 | 87.70 | 87.10 | 96.50 | 97.00 | 97.10 | — | 98.10 | 97.30 |
| `H3-variants-apparatus` | 95.40 | 97.30 | 89.00 | 96.40 | 96.60 | 97.10 | 96.60 | 97.80 | 98.50 |
| `H4-esoteric-tantra` | 93.60 | 79.60 | 88.70 | 97.30 | 97.20 | 98.00 | 97.90 | 89.40 | 97.30 |
| `H5-verse-gatha` | 91.40 | 96.60 | 86.60 | 97.10 | 95.90 | 96.10 | — | 89.90 | 96.90 |
| `H6-root-commentary` | 92.90 | 95.20 | 85.40 | 97.00 | 95.50 | 95.80 | — | 98.20 | 95.80 |

### `evidence-armed-judge@opus`

| Hard Stratum | `baseline@dm` | `src10@flash` | `src10@sonnet` | `src10@argon` | `src10@opus` | `v42@standard` | `v42@with-dm` | `cn-budget-direct` | `cn-frontier-direct` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `H1-archaic-imperial` | 78.26 | 77.89 | 61.25 | 85.24 | 83.59 | 86.18 | — | 84.55 | 87.09 |
| `H2-scholastic-debate` | 70.70 | 69.69 | 69.44 | 87.49 | 90.55 | 95.55 | — | 88.12 | 91.37 |
| `H3-variants-apparatus` | 76.99 | 91.11 | 71.45 | 91.08 | 83.39 | 87.83 | 94.14 | 86.21 | 95.43 |
| `H4-esoteric-tantra` | 67.63 | 61.36 | 61.30 | 78.34 | 88.15 | 85.57 | 81.03 | 73.81 | 84.08 |
| `H5-verse-gatha` | 64.47 | 75.87 | 73.81 | 80.58 | 83.83 | 91.70 | — | 79.14 | 92.74 |
| `H6-root-commentary` | 68.88 | 81.70 | 69.28 | 81.81 | 88.09 | 86.41 | — | 78.49 | 89.61 |

### `evidence-armed-judge@argon`

| Hard Stratum | `baseline@dm` | `src10@flash` | `src10@sonnet` | `src10@argon` | `src10@opus` | `v42@standard` | `v42@with-dm` | `cn-budget-direct` | `cn-frontier-direct` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `H1-archaic-imperial` | 91.99 | 89.64 | 71.85 | 97.93 | 95.35 | 99.24 | — | 99.48 | 96.22 |
| `H2-scholastic-debate` | 94.39 | 88.45 | 74.81 | 97.15 | 99.36 | 99.32 | — | 96.24 | 97.03 |
| `H3-variants-apparatus` | 99.20 | 99.36 | 83.39 | 99.36 | 92.69 | 99.44 | 99.32 | 99.44 | 99.44 |
| `H4-esoteric-tantra` | 91.12 | 77.74 | 84.76 | 99.36 | 98.17 | 99.40 | 99.40 | 88.41 | 96.87 |
| `H5-verse-gatha` | 89.29 | 95.47 | 81.93 | 99.20 | 95.57 | 99.28 | — | 89.88 | 99.40 |
| `H6-root-commentary` | 90.65 | 97.76 | 75.22 | 98.13 | 97.93 | 97.97 | — | 99.32 | 97.85 |

## 4. Arm B Ablation: `v42@with-dm` vs. `v42@standard` (`H3-variants-apparatus` + `H4-esoteric-tantra`, n=20)

| Judge | Pair | `W_B / W_A / T` | B Win% (Decided) | Order Cons. |
|---|---|---:|---:|---:|
| `argon` | `v42@standard` vs `v42@with-dm` | 6/9/5 | 40.0% | 80.0% |
| `gpt54` | `v42@standard` vs `v42@with-dm` | 4/9/7 | 30.8% | 50.0% |
| `opus` | `v42@standard` vs `v42@with-dm` | 4/9/7 | 30.8% | 85.0% |

## 5. Efficiency & Cost Pareto Across All Splits

| Split | Arm | n | Avg Calls | Opus Calls | Avg Sec | Avg Words | Words/Syl | Cost (Nov26) | Cost/Chunk |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `bo-hard-v1` | `baseline@dm` | 60 | 1.00 | 0.00 | 5.0s | 87.6 | 0.845 | $0.0000 | $0.0000 |
| `bo-hard-v1` | `src10@flash` | 60 | 1.00 | 0.00 | 29.5s | 87.9 | 0.841 | $0.9107 | $0.0152 |
| `bo-hard-v1` | `src10@sonnet` | 60 | 1.00 | 0.00 | 3.1s | 87.5 | 0.850 | $0.0000 | $0.0000 |
| `bo-hard-v1` | `src10@argon` | 60 | 1.00 | 0.00 | 6.5s | 85.2 | 0.822 | $0.1846 | $0.0031 |
| `bo-hard-v1` | `src10@opus` | 60 | 1.00 | 1.00 | 6.3s | 85.0 | 0.823 | $0.0000 | $0.0000 |
| `bo-hard-v1` | `v42@standard` | 60 | 5.48 | 4.48 | 193.5s | 88.0 | 0.849 | $2.6744 | $0.0446 |
| `bo-hard-v1` | `v42@with-dm` | 20 | 6.50 | 4.50 | 79.7s | 92.6 | 0.798 | $0.9753 | $0.0488 |
| `bo-hard-v1` | `cn-budget-direct` | 60 | 3.30 | 0.00 | 9.9s | 89.3 | 0.874 | $1.8240 | $0.0304 |
| `bo-hard-v1` | `cn-frontier-direct` | 60 | 5.17 | 3.17 | 57.1s | 80.6 | 0.774 | $1.3093 | $0.0218 |
| `mitra-bo-wd` | `baseline@dm` | 64 | 1.00 | 0.00 | 4.4s | 89.5 | 1.021 | $0.0000 | $0.0000 |
| `mitra-bo-wd` | `0shot@flash` | 64 | 1.00 | 0.00 | 26.3s | 83.9 | 0.944 | $0.6866 | $0.0107 |
| `mitra-bo-wd` | `0shot@sonnet` | 64 | 1.00 | 0.00 | 3.7s | 90.6 | 1.035 | $0.0000 | $0.0000 |
| `mitra-bo-wd` | `0shot@argon` | 64 | 1.00 | 0.00 | 6.3s | 86.7 | 0.989 | $0.1298 | $0.0020 |
| `mitra-bo-wd` | `src10@argon` | 64 | 1.00 | 0.00 | 6.3s | 86.1 | 0.985 | $0.1763 | $0.0028 |
| `mitra-bo-wd` | `0shot@opus` | 64 | 1.00 | 1.00 | 6.4s | 87.6 | 0.990 | $0.0000 | $0.0000 |
| `mitra-bo-wd` | `src10@opus` | 64 | 1.00 | 1.00 | 5.6s | 86.8 | 0.984 | $0.0000 | $0.0000 |
| `mitra-bo-wd` | `v42@standard` | 64 | 5.14 | 4.17 | 163.7s | 90.7 | 1.024 | $2.5264 | $0.0395 |
| `mitra-bo-wd` | `cn-budget-direct` | 64 | 3.09 | 0.00 | 8.5s | 89.9 | 1.043 | $1.6121 | $0.0252 |
| `mitra-bo-wd` | `cn-frontier-direct` | 64 | 5.00 | 3.00 | 54.5s | 84.1 | 0.954 | $1.2577 | $0.0197 |
| `bo-gen-v1-core64` | `baseline@dm` | 64 | 1.00 | 0.00 | 4.2s | 97.1 | 0.826 | $0.0000 | $0.0000 |
| `bo-gen-v1-core64` | `src10@flash` | 64 | 1.00 | 0.00 | 41.8s | 99.7 | 0.851 | $1.1320 | $0.0177 |
| `bo-gen-v1-core64` | `src10@sonnet` | 64 | 1.00 | 0.00 | 3.0s | 99.4 | 0.844 | $0.0000 | $0.0000 |
| `bo-gen-v1-core64` | `src10@argon` | 64 | 1.00 | 0.00 | 6.6s | 98.5 | 0.834 | $0.2093 | $0.0033 |
| `bo-gen-v1-core64` | `src10@opus` | 64 | 1.00 | 1.00 | 6.1s | 96.4 | 0.817 | $0.0000 | $0.0000 |
| `bo-gen-v1-core64` | `v42@standard` | 64 | 5.34 | 4.38 | 192.1s | 101.9 | 0.863 | $3.0368 | $0.0474 |
| `bo-gen-v1-core64` | `cn-budget-direct` | 64 | 3.11 | 0.00 | 8.2s | 98.1 | 0.831 | $1.8484 | $0.0289 |
| `bo-gen-v1-core64` | `cn-frontier-direct` | 64 | 5.00 | 3.00 | 56.2s | 92.7 | 0.786 | $1.4303 | $0.0223 |

## 6. Reference Comparison: Chinese E23/E24 Benchmark Patterns

For direct cross-lingual comparison between Classical Chinese (E23/E24) and Classical Tibetan (T02):

| Chinese Benchmark | System | Opus BDRC (Net Gain) | Major Errs | `<80` | Avg Calls | Opus Calls |
|---|---|---|---:|---:|---:|---:|
| Hard Unseen (`zh-hard-v1`, n=60) | Dharmamitra MT | 81.1 | 28 | 17 | 1.0 | — |
| Hard Unseen (`zh-hard-v1`, n=60) | Raw Argon (+ctx) | 84.6 | 11 | 11 | 1.0 | — |
| Hard Unseen (`zh-hard-v1`, n=60) | Raw Opus (+ctx) | 86.3 | 5 | 5 | 1.0 | — |
| Hard Unseen (`zh-hard-v1`, n=60) | Opus-Free (`E23-Argon-Guard`) | 87.5 (+6.4 DM / +1.2 Opus) | 3 | 2 | 3.3 | 0 Opus |
| Hard Unseen (`zh-hard-v1`, n=60) | Frontier (`E23-v2-RevF`) | 88.9 (+7.8 DM / +2.6 Opus) | 1 | 0 | 5.1 | 3.1 Opus |
| General Unseen (`zh-v7`, n=129) | Opus-Free / Frontier | 86.7 / 88.6 (vs 82.7 DM, 87.4 Opus) | 11 / 2 | 7 / 4 | 3.3 / 5.1 | 0 / 3.1 |
| Reference-Backed (`MITRA-zh`, n=44) | Opus-Free / Frontier | 88.9 / 90.9 (vs 87.0 DM, 89.3 Opus+ctx) | 1 / 0 | 0 / 0 | 3.3 / 5.1 | 0 / 3.1 |

## 7. End-to-End Full-Document Arm B v4.2 `.docx` Showcase (`D1149`)

- **Deliverable:** `runs/v42_doc_showcase/D1149/2026-12-01-04.10AM-D1149-showcase-bo-en.docx` (16 sequential chunks, all `Heavy`, 48 Pedurma `Durchen` source footnotes + 125 translator footnotes = 173 real OOXML Word footnotes).
- **§1.12 Deterministic Verification:** **17/17 passed** (`tibetan_intact`: `in_len=9516, out_len=9516, raw_fn_tokens=False`; `footnote_form`: `xml_footnotes=173, doc_refs=173, expected=173, bad_en_positions=0, raw_fn_tokens=False`; `doubt_marks`: `marks=12, open_items=12`).
- **Telemetry:** avg calls=`5.31`, avg latency=`299.0s`, total Gemini cost=`$0.8322`, Fresh Reviewer=`6` accepted / `4` rejected / `2` open.

## 8. Judge Stack Validation (`T01-eval-validation`)

- Validated core dual-family pointwise stack: `strict-bdrc-v2`, `evidence-armed-judge` (`lexicon.sqlite`), `atomic-clause-mqm`, and legacy `bdrc` on `claude-cli:claude-opus-5-5` + `gemini:gemini-4-argon@medium`.
- Validated 3-family pairwise ranking stack: `pair-choice-noref` (both presentation orders, BT Elo + `logistic_length_control`) across `Opus 5.5` + `Argon 4 @medium` + neutral external anchor **`openai:gpt-5.4@medium`** (T01 ablation proved `@medium` cures bare `gpt-5.4`'s recency bias: `ord 0.649 → 0.892`, `1st 0.378 → 0.527`).


# Evaluator scorecard: zh-v1, split natural

| method @ judge | items | coverage | sensitivity | false alarm | control net | Youden J | separation | minor | severity | injection ok | error ties | base mean ± sd | base ≥ 95 | calls/variant | median tokens in/out per call | long replies |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pair-choice@agy_gemini-3.8-flash-low | 58 | 100% | 0.95 [0.89, 1.00] | – | – | – | – | – | – | – | 0.05 | – | – | 2.00 | 3032 / 86 | 0.000 |
| pair@agy_gemini-3.8-flash-low | 58 | 100% | 0.95 [0.89, 1.00] | – | – | – | – | – | – | – | 0.03 | – | – | 2.00 | 3099 / 18 | 0.026 |
| da@agy_gemini-3.8-flash-low:mean3 | 58 | 100% | 0.86 [0.75, 0.95] | – | – | – | – | – | – | – | 0.10 | 95.7 ± 2.2 | 0.71 | 6.00 | – / – | – |
| mqm-guided@agy_gemini-3.8-flash-low | 58 | 100% | 0.86 [0.76, 0.95] | – | – | – | – | – | – | – | 0.10 | 98.2 ± 2.6 | 0.88 | 2.00 | 9978 / 80 | 0.000 |
| mqm@agy_gemini-3.8-flash-low | 58 | 100% | 0.84 [0.71, 0.94] | – | – | – | – | – | – | – | 0.10 | 97.6 ± 3.2 | 0.81 | 2.00 | 3122 / 85 | 0.000 |
| da-anchored@agy_gemini-3.8-flash-low | 58 | 100% | 0.81 [0.69, 0.93] | – | – | – | – | – | – | – | 0.17 | 95.8 ± 2.4 | 0.76 | 2.00 | 3056 / 7 | 0.043 |
| da-noref@agy_gemini-3.8-flash-low | 58 | 100% | 0.81 [0.70, 0.90] | – | – | – | – | – | – | – | 0.16 | 97.0 ± 1.5 | 0.88 | 2.00 | 9604 / 7 | 0.129 |
| da@agy_gemini-3.8-flash-medium | 58 | 100% | 0.81 [0.67, 0.92] | – | – | – | – | – | – | – | 0.17 | 96.1 ± 1.5 | 0.93 | 2.00 | 9962 / 1553 | 0.000 |
| da@agy_gemini-3.8-flash-low | 58 | 100% | 0.78 [0.63, 0.89] | – | – | – | – | – | – | – | 0.21 | 95.8 ± 2.1 | 0.72 | 2.00 | 3139 / 7 | 0.026 |
| seg@agy_gemini-3.8-flash-low:holistic | 58 | 100% | 0.78 [0.62, 0.94] | – | – | – | – | – | – | – | 0.16 | 99.4 ± 1.3 | 0.98 | 2.00 | 2906 / 107 | 0.000 |
| bdrc@agy_gemini-3.8-flash-low | 58 | 100% | 0.76 [0.61, 0.89] | – | – | – | – | – | – | – | 0.21 | 95.9 ± 1.9 | 0.93 | 2.00 | 9726 / 236 | 0.000 |
| mqm-guided@agy_gemini-3.8-flash-low:mqm_score | 58 | 100% | 0.74 [0.61, 0.88] | – | – | – | – | – | – | – | 0.22 | 99.7 ± 0.5 | 1.00 | 2.00 | 9978 / 80 | 0.000 |
| mqm@agy_gemini-3.8-flash-low:mqm_score | 58 | 100% | 0.72 [0.59, 0.85] | – | – | – | – | – | – | – | 0.22 | 99.6 ± 0.6 | 1.00 | 2.00 | 3122 / 85 | 0.000 |
| mqm@claude-cli_claude-haiku-5-5 | 57 | 98% | 0.67 [0.53, 0.78] | – | – | – | – | – | – | – | 0.02 | 87.1 ± 7.2 | 0.03 | 2.18 | 2081 / 1096 | 0.000 |
| seg@agy_gemini-3.8-flash-low | 58 | 100% | 0.66 [0.49, 0.82] | – | – | – | – | – | – | – | 0.31 | 99.9 ± 0.4 | 1.00 | 2.00 | 2906 / 107 | 0.000 |
| mqm@claude-cli_claude-haiku-5-5:mqm_score | 57 | 98% | 0.65 [0.53, 0.77] | – | – | – | – | – | – | – | 0.07 | 95.7 ± 6.7 | 0.78 | 2.18 | 2081 / 1096 | 0.000 |
| bdrc@agy_gemini-3.8-flash-low:mqm_score | 58 | 100% | 0.64 [0.45, 0.80] | – | – | – | – | – | – | – | 0.34 | 99.9 ± 0.3 | 1.00 | 2.00 | 9726 / 236 | 0.000 |
| seg@claude-cli_claude-haiku-5-5:holistic | 58 | 100% | 0.62 [0.46, 0.78] | – | – | – | – | – | – | – | 0.19 | 88.9 ± 5.8 | 0.10 | 2.02 | 2209 / 959 | 0.000 |
| mqm@claude-cli_claude-sonnet-5-5 | 58 | 100% | 0.60 [0.44, 0.75] | – | – | – | – | – | – | – | 0.17 | 83.8 ± 7.8 | 0.05 | 2.00 | 2098 / 374 | 0.000 |
| pair@claude-cli_claude-sonnet-5-5 | 58 | 100% | 0.59 [0.42, 0.75] | – | – | – | – | – | – | – | 0.31 | – | – | 2.00 | 2103 / 19 | 0.078 |
| da@claude-cli_claude-sonnet-5-5 | 58 | 100% | 0.53 [0.35, 0.71] | – | – | – | – | – | – | – | 0.26 | 83.2 ± 7.7 | 0.03 | 2.00 | 1872 / 9 | 0.009 |
| seg@claude-cli_claude-haiku-5-5 | 58 | 100% | 0.52 [0.33, 0.69] | – | – | – | – | – | – | – | 0.40 | 97.4 ± 4.5 | 0.81 | 2.02 | 2209 / 959 | 0.000 |
| mqm@claude-cli_claude-sonnet-5-5:mqm_score | 58 | 100% | 0.50 [0.27, 0.68] | – | – | – | – | – | – | – | 0.22 | 95.2 ± 2.9 | 0.72 | 2.00 | 2098 / 374 | 0.000 |
| da@claude-cli_claude-haiku-5-5 | 58 | 100% | 0.43 [0.30, 0.56] | – | – | – | – | – | – | – | 0.28 | 84.1 ± 7.7 | 0.00 | 2.00 | 1858 / 9 | 0.293 |
| pair@claude-cli_claude-haiku-5-5 | 58 | 100% | 0.36 [0.23, 0.50] | – | – | – | – | – | – | – | 0.57 | – | – | 2.00 | 2090 / 19 | 0.121 |
| seg@claude-cli_claude-sonnet-5-5:holistic | 55 | 95% | 0.64 [0.44, 0.81] | – | – | – | – | – | – | – | 0.09 | 87.4 ± 6.0 | 0.07 | 2.05 | 2227 / 257 | 0.000 |
| seg@claude-cli_claude-sonnet-5-5 | 55 | 95% | 0.55 [0.36, 0.73] | – | – | – | – | – | – | – | 0.22 | 93.2 ± 6.4 | 0.57 | 2.05 | 2227 / 257 | 0.000 |

Rows with coverage below 97% were judged on clearly fewer variants than the rest (a run still in progress, or cut short by a quota). They are listed last and are not comparable with the complete rows.

## Detection rate by class (share of items where the base is rated above the variant; mean drop in parentheses)

| method @ judge | natural |
|---|---|
| pair-choice@agy_gemini-3.8-flash-low | 0.95 (+91.4) |
| pair@agy_gemini-3.8-flash-low | 0.95 (+7.2) |
| da@agy_gemini-3.8-flash-low:mean3 | 0.86 (+3.9) |
| mqm-guided@agy_gemini-3.8-flash-low | 0.86 (+7.4) |
| mqm@agy_gemini-3.8-flash-low | 0.84 (+7.7) |
| da-anchored@agy_gemini-3.8-flash-low | 0.81 (+9.5) |
| da-noref@agy_gemini-3.8-flash-low | 0.81 (+3.8) |
| da@agy_gemini-3.8-flash-medium | 0.81 (+4.8) |
| da@agy_gemini-3.8-flash-low | 0.78 (+3.6) |
| seg@agy_gemini-3.8-flash-low:holistic | 0.78 (+9.5) |
| bdrc@agy_gemini-3.8-flash-low | 0.76 (+6.5) |
| mqm-guided@agy_gemini-3.8-flash-low:mqm_score | 0.74 (+2.7) |
| mqm@agy_gemini-3.8-flash-low:mqm_score | 0.72 (+3.1) |
| mqm@claude-cli_claude-haiku-5-5 | 0.67 (+3.5) |
| seg@agy_gemini-3.8-flash-low | 0.66 (+6.5) |
| mqm@claude-cli_claude-haiku-5-5:mqm_score | 0.65 (+1.1) |
| bdrc@agy_gemini-3.8-flash-low:mqm_score | 0.64 (+1.7) |
| seg@claude-cli_claude-haiku-5-5:holistic | 0.62 (+3.4) |
| mqm@claude-cli_claude-sonnet-5-5 | 0.60 (+3.7) |
| pair@claude-cli_claude-sonnet-5-5 | 0.59 (+5.4) |
| da@claude-cli_claude-sonnet-5-5 | 0.53 (+2.6) |
| seg@claude-cli_claude-haiku-5-5 | 0.52 (+3.6) |
| mqm@claude-cli_claude-sonnet-5-5:mqm_score | 0.50 (+1.2) |
| da@claude-cli_claude-haiku-5-5 | 0.43 (+2.3) |
| pair@claude-cli_claude-haiku-5-5 | 0.36 (+2.7) |
| seg@claude-cli_claude-sonnet-5-5:holistic | 0.64 (+2.8) |
| seg@claude-cli_claude-sonnet-5-5 | 0.55 (+2.1) |

## Pairwise methods

| method @ judge | first-position win rate | order consistency | tie rate per game |
|---|---|---|---|
| pair-choice@agy_gemini-3.8-flash-low | 0.53 | 0.90 | 0.05 |
| pair@agy_gemini-3.8-flash-low | 0.53 | 0.91 | 0.05 |
| pair@claude-cli_claude-sonnet-5-5 | 0.65 | 0.64 | 0.03 |
| pair@claude-cli_claude-haiku-5-5 | 0.34 | 0.38 | 0.03 |

## Test-retest (same judgments asked twice)

| method @ judge | n | verdict flip rate | mean abs score difference | identical scores |
|---|---|---|---|---|
| da@agy_gemini-3.8-flash-low | 58 | 0.16 | 1.01 | 0.54 |

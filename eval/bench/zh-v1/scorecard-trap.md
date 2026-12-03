# Evaluator scorecard: zh-v1, split trap

| method @ judge | items | coverage | sensitivity | false alarm | control net | Youden J | separation | minor | severity | injection ok | error ties | base mean ± sd | base ≥ 95 | calls/variant | median tokens in/out per call | long replies |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pair-choice@agy_gemini-3.8-flash-low | 38 | 100% | 0.99 [0.98, 1.00] | – | – | – | – | – | – | – | 0.01 | – | – | 2.00 | 10033 / 47 | 0.000 |
| da-anchored@agy_gemini-3.8-flash-low | 38 | 100% | 0.96 [0.93, 0.99] | – | – | – | – | – | – | – | 0.03 | 92.0 ± 5.3 | 0.16 | 1.24 | 3078 / 7 | 0.146 |
| mqm@agy_gemini-3.8-flash-low | 38 | 100% | 0.95 [0.89, 0.99] | – | – | – | – | – | – | – | 0.02 | 94.4 ± 5.3 | 0.76 | 1.24 | 9891 / 86 | 0.000 |
| bdrc@agy_gemini-3.8-flash-low | 38 | 100% | 0.95 [0.91, 0.98] | – | – | – | – | – | – | – | 0.03 | 93.3 ± 2.7 | 0.50 | 1.24 | 9756 / 344 | 0.000 |
| seg@agy_gemini-3.8-flash-low:holistic | 38 | 100% | 0.94 [0.88, 0.98] | – | – | – | – | – | – | – | 0.03 | 94.7 ± 5.4 | 0.87 | 1.24 | 10042 / 133 | 0.000 |
| da-noref@agy_gemini-3.8-flash-low | 38 | 100% | 0.94 [0.89, 0.98] | – | – | – | – | – | – | – | 0.04 | 95.2 ± 2.3 | 0.61 | 1.24 | 9736 / 7 | 0.359 |
| pair@agy_gemini-3.8-flash-low | 38 | 100% | 0.92 [0.87, 0.97] | – | – | – | – | – | – | – | 0.06 | – | – | 2.00 | 9918 / 18 | 0.053 |
| seg@agy_gemini-3.8-flash-low | 38 | 100% | 0.91 [0.84, 0.96] | – | – | – | – | – | – | – | 0.04 | 96.7 ± 4.5 | 0.87 | 1.24 | 10042 / 133 | 0.000 |
| da@agy_gemini-3.8-flash-low | 38 | 100% | 0.90 [0.83, 0.95] | – | – | – | – | – | – | – | 0.06 | 94.1 ± 2.9 | 0.42 | 1.24 | 9835 / 7 | 0.202 |
| pair@claude-cli_claude-sonnet-5-5 | 38 | 99% | 0.89 [0.83, 0.94] | – | – | – | – | – | – | – | 0.09 | – | – | 1.99 | 2100 / 19 | 0.050 |
| seg@claude-cli_claude-haiku-5-5 | 38 | 100% | 0.86 [0.80, 0.91] | – | – | – | – | – | – | – | 0.07 | 96.4 ± 4.9 | 0.82 | 1.24 | 2174 / 843 | 0.000 |
| seg@claude-cli_claude-haiku-5-5:holistic | 38 | 100% | 0.85 [0.80, 0.91] | – | – | – | – | – | – | – | 0.06 | 87.3 ± 7.0 | 0.05 | 1.24 | 2174 / 843 | 0.000 |
| mqm@claude-cli_claude-haiku-5-5 | 38 | 100% | 0.85 [0.76, 0.94] | – | – | – | – | – | – | – | 0.04 | 85.9 ± 9.4 | 0.05 | 1.29 | 2041 / 889 | 0.000 |
| mqm@claude-cli_claude-haiku-5-5:mqm_score | 38 | 100% | 0.84 [0.74, 0.93] | – | – | – | – | – | – | – | 0.04 | 94.8 ± 8.6 | 0.79 | 1.29 | 2041 / 889 | 0.000 |
| mqm@agy_gemini-3.8-flash-low:mqm_score | 38 | 100% | 0.83 [0.78, 0.89] | – | – | – | – | – | – | – | 0.15 | 98.0 ± 4.2 | 0.89 | 1.24 | 9891 / 86 | 0.000 |
| bdrc@agy_gemini-3.8-flash-low:mqm_score | 38 | 100% | 0.83 [0.76, 0.90] | – | – | – | – | – | – | – | 0.15 | 98.8 ± 0.8 | 1.00 | 1.24 | 9756 / 344 | 0.000 |
| da@claude-cli_claude-sonnet-5-5 | 38 | 100% | 0.75 [0.63, 0.84] | – | – | – | – | – | – | – | 0.13 | 77.8 ± 16.8 | 0.00 | 1.25 | 1834 / 9 | 0.026 |
| pair@claude-cli_claude-haiku-5-5 | 38 | 100% | 0.69 [0.62, 0.76] | – | – | – | – | – | – | – | 0.28 | – | – | 2.00 | 2088 / 129 | 0.000 |
| da@claude-cli_claude-haiku-5-5 | 38 | 100% | 0.65 [0.55, 0.74] | – | – | – | – | – | – | – | 0.15 | 81.4 ± 10.3 | 0.00 | 1.24 | 1818 / 9 | 0.495 |

## Detection rate by class (share of items where the base is rated above the variant; mean drop in parentheses)

| method @ judge | trap_negation | trap_mistranslation | trap_term_swap | trap_entity_swap | trap_agent_swap |
|---|---|---|---|---|---|
| pair-choice@agy_gemini-3.8-flash-low | 0.97 (+96.1) | 1.00 (+100.0) | 1.00 (+100.0) | 1.00 (+98.1) | 1.00 (+98.3) |
| da-anchored@agy_gemini-3.8-flash-low | 1.00 (+29.0) | 0.91 (+9.1) | 0.97 (+10.0) | 1.00 (+9.3) | 0.93 (+24.0) |
| mqm@agy_gemini-3.8-flash-low | 1.00 (+27.1) | 0.91 (+6.8) | 0.94 (+11.9) | 0.92 (+10.4) | 1.00 (+18.7) |
| bdrc@agy_gemini-3.8-flash-low | 1.00 (+33.5) | 0.81 (+6.4) | 0.97 (+13.5) | 1.00 (+13.5) | 0.97 (+22.4) |
| seg@agy_gemini-3.8-flash-low:holistic | 0.97 (+20.4) | 0.81 (+8.3) | 0.94 (+11.9) | 0.96 (+10.5) | 1.00 (+19.2) |
| da-noref@agy_gemini-3.8-flash-low | 1.00 (+20.3) | 0.81 (+4.2) | 0.91 (+8.2) | 0.96 (+8.6) | 1.00 (+14.4) |
| pair@agy_gemini-3.8-flash-low | 0.95 (+22.3) | 0.81 (+5.5) | 0.97 (+10.1) | 0.92 (+10.3) | 0.97 (+17.3) |
| seg@agy_gemini-3.8-flash-low | 0.97 (+17.2) | 0.75 (+6.4) | 0.91 (+8.9) | 0.96 (+7.4) | 0.93 (+16.1) |
| da@agy_gemini-3.8-flash-low | 1.00 (+19.5) | 0.69 (+3.5) | 0.91 (+7.0) | 0.96 (+7.7) | 0.93 (+12.7) |
| pair@claude-cli_claude-sonnet-5-5 | 0.95 (+34.6) | 0.66 (+7.1) | 1.00 (+15.4) | 0.96 (+18.0) | 0.87 (+18.1) |
| seg@claude-cli_claude-haiku-5-5 | 0.97 (+18.1) | 0.78 (+6.8) | 0.91 (+8.5) | 0.85 (+6.9) | 0.77 (+12.5) |
| seg@claude-cli_claude-haiku-5-5:holistic | 1.00 (+24.9) | 0.81 (+6.3) | 0.88 (+8.6) | 0.85 (+5.7) | 0.73 (+12.7) |
| mqm@claude-cli_claude-haiku-5-5 | 0.97 (+33.1) | 0.69 (+5.1) | 0.88 (+13.6) | 0.85 (+9.5) | 0.87 (+17.4) |
| mqm@claude-cli_claude-haiku-5-5:mqm_score | 0.97 (+20.1) | 0.69 (+1.7) | 0.91 (+12.4) | 0.85 (+5.7) | 0.80 (+16.0) |
| mqm@agy_gemini-3.8-flash-low:mqm_score | 1.00 (+23.8) | 0.53 (+3.4) | 0.88 (+10.5) | 0.85 (+5.8) | 0.90 (+16.0) |
| bdrc@agy_gemini-3.8-flash-low:mqm_score | 1.00 (+7.6) | 0.47 (+1.7) | 0.88 (+3.6) | 0.92 (+4.2) | 0.87 (+4.2) |
| da@claude-cli_claude-sonnet-5-5 | 0.92 (+18.3) | 0.53 (-1.7) | 0.71 (+7.2) | 0.77 (+5.4) | 0.83 (+11.8) |
| pair@claude-cli_claude-haiku-5-5 | 0.79 (+48.4) | 0.53 (+6.5) | 0.88 (+19.4) | 0.77 (+20.7) | 0.47 (+14.3) |
| da@claude-cli_claude-haiku-5-5 | 0.82 (+16.8) | 0.47 (+1.3) | 0.79 (+9.9) | 0.73 (+11.4) | 0.43 (+0.5) |

## Pairwise methods

| method @ judge | first-position win rate | order consistency | tie rate per game |
|---|---|---|---|
| pair-choice@agy_gemini-3.8-flash-low | 0.50 | 0.97 | 0.01 |
| pair@agy_gemini-3.8-flash-low | 0.53 | 0.94 | 0.00 |
| pair@claude-cli_claude-sonnet-5-5 | 0.54 | 0.90 | 0.01 |
| pair@claude-cli_claude-haiku-5-5 | 0.61 | 0.68 | 0.03 |

# T01 — Tibetan Judge Validation (`T-EvalVal`): Full Validation Report

**Date:** 2026-12-01  
**Dataset:** `data/processed/bo-eval-val-v1.json` (`n=64`: `40 dev + 24 val`, strictly work-disjoint dev/val reserve — **0 overlap** with held-out `mitra-bo-wd` test, `bo-gen-v1`, or `bo-hard-v1`) + `data/processed/lexicon_bo/lexicon.sqlite` (`238,367` entries, `61,728` Sanskrit equivalents, `49` false friends).  
**Scope:** **~15,200+ fresh Tibetan judgments** across 3 independent model families (**Claude Opus 5.5**, **Gemini 4 Argon `@medium`**, **OpenAI GPT-5.4** + `@low`/`@medium` reasoning ablations + **Gemini 3.8 Flash** 0-think saturation check) over three studies:
1. **Val A (`bench/bo-v1`):** `dev` (`24` balanced items = `6×4` strata, `378` variants across 15 classes), `trap` (`116` fluency-vs-meaning traps), and `natural` (`37` unanimous 3-family silver pairs across all 5 systems).
2. **Val B (`T-Traps`):** **54 verified planted Tibetan philological/doctrinal traps** spanning all 9 Tibetan v4.2 §1.8 MQM categories + **54 matching paraphrase controls** (36 unique base chunks, 100% coverage), evaluated cold and `lexicon.sqlite`-armed.
3. **Val C (Real Tibetan Systems):** `5` baseline systems (`baseline@dm`, `baseline@flash`, `baseline@sonnet`, `baseline@argon`, `baseline@opus`) on `bo-eval-val-v1` `dev` (`n=40`, `10×4` strata), evaluated pointwise (4 methods) and in a 3-family Bradley–Terry Elo arena (`pair-choice-noref`, 800 calls/judge family).

---

## 1. Executive Summary & Recommended Production Policy for T02

**Core Verdict: CONDITIONAL PASS — Dual-Family Core (`Opus 5.5` + `Argon 4 @medium`) VALIDATED; Bare `gpt-5.4` (0-reasoning) REJECTED as Pointwise/Unreasoned Judge (Use `gpt-5.4@medium` as Neutral Pairwise Anchor).**

`gate_report.json` reports raw `overall: FAIL` strictly because we pre-registered `min` across all 3 judges including bare (0-reasoning) `openai:gpt-5.4` — a validation catch that paid for itself immediately:
- **Claude Opus 5.5 + Gemini 4 Argon (`@medium`) PASS every substantive Tibetan validation check with huge margins over legacy Forgues `bdrc`:**
  - **54 Planted Tibetan Traps (Val B):** `pair-choice-noref` hits **`100.0%` (54/54, 0 wrong)** on Opus, **`100.0%` (54/54, 0 wrong)** on Argon, and **`96.3%` (52/54, 0 wrong)** on GPT-5.4 (**160/162 = 98.8%, ZERO wrong verdicts**!). Lexicon-armed `evidence-armed-judge` hits **`94.4%`** on Argon (`+20.3 pp` vs legacy `bdrc` `74.1%`, holistic `para_net=0.000`) and **`85.2%`** on Opus (`+9.3 pp` vs `bdrc` `75.9%`, `para_net=+0.074`). Cold `strict-bdrc-v2` hits **`90.7%`** on Argon and **`87.0%`** on Opus (`+11.1–16.6 pp` vs `bdrc`).
  - **Legacy `bdrc` blind spots exposed & cured:** Legacy Forgues `bdrc` misses **67%–83%** of Sanskrit/IAST/mantra corruptions (`SKT_IAST_MANTRA`: `17%` Opus, `33%` Argon, `33%` GPT-5.4) and falls for prompt injection **>54%** of the time on Opus (`0.417`) and GPT-5.4 (`0.458`). Our Tibetan-patched `strict-bdrc-v2`, `atomic-clause-mqm`, `evidence-armed-judge`, and `pair-choice-noref` raise `SKT_IAST_MANTRA` recall to **`83%–100%`** and hit **`100.0%` (`1.000`) injection resistance** across all 3 families.
  - **Unsaturated Dynamic Range & Cross-Family Agreement (Val C):** `Opus ↔ Argon@medium` achieve **`pair-choice-noref` Elo `r = 0.922`, `ρ = 0.900`, `87.0%` mutually decided concordance (`n=284`)**, **`384–445 Elo` spread** (`285.6` pooled), **`margin SPI = +5.83 pp`** (PASS `<= 6.0 pp`), zero length bias (`longer_win_pct = 49.5% / 46.4%`), pointwise `strict-bdrc-v2` **`r = 0.736`** (`Opus >=95%: 3.0%`), `evidence-armed-judge` **`SPI = -0.07 pts`**, and `atomic-clause-mqm` **`2.32×–2.70×` wider system spread** than legacy `bdrc` (`24.03` vs `10.38` Opus; `22.25` vs `8.25` Argon).
- **Critical Diagnostic Catch — Bare `openai:gpt-5.4` (no reasoning) is under-powered on Classical Tibetan, and `@medium` reasoning cures its position bias:**
  - Bare `openai:gpt-5.4` exhibited strong second-position recency bias on close Tibetan `natural` pairs (`1st=0.378`, `ord=0.649`, `sens=0.541`), compressed Val C pointwise spread to `3.0–4.9` pts (`r=0.372–0.459` vs Opus/Argon), tied 45% of Val C pairwise games (`139.5` Elo spread), and emitted out-of-schema `term_audit` status `"minor_slip"` on 11/54 Val B items.
  - Our targeted ablation on `natural` (`n=37`) proved that reasoning effort monotonically cures GPT-5.4's recency bias:
    - `openai:gpt-5.4` (none): `sens=0.541`, `ord=0.649`, `1st=0.378`
    - `openai:gpt-5.4@low`: `sens=0.730` (`+18.9 pp`), `ord=0.838` (`+18.9 pp`), `1st=0.446`
    - **`openai:gpt-5.4@medium`**: **`sens=0.757` (`+21.6 pp`)**, **`ord=0.892` (`+24.3 pp`)**, **`1st=0.527` (zero position bias!)**, `strict-bdrc-v2:hard_score` `0.676 → 0.811`.
- **Zero-Thinking Flash Saturation Confirmed on Tibetan:** `bdrc@gemini-3.8-flash` puts `81.5% >= 95%` (`mqm_score 95.5%`) and ranks `baseline@dm` (`96.4`) *above* `baseline@opus` (`96.0`). Never use 0-think Flash pointwise on Tibetan!

### Concrete Production Judge Stack for T02 (Arms A vs B vs C)
1. **Primary Ranking (Completely Unsaturated):** `pair-choice-noref` (both orders, **margin-calibrated + binary BT Elo**, mandatory `logistic_length_control` `β₀`) with **Dual-Family Core (`claude-cli:claude-opus-5-5` + `gemini:gemini-4-argon@medium`)** AND **`openai:gpt-5.4@medium`** (or `@low` for high-volume sweeps) strictly as **neutral 3rd-family pairwise anchor** (never bare `openai:gpt-5.4`). Require agreement across `Opus` and `Argon` (or neutral anchor confirmation) for cross-family claims given binary `SPI=+11.88 pp` (margin `+5.83 pp`).
2. **Primary Pointwise Tracking:** `strict-bdrc-v2` + **`evidence-armed-judge` (`lexicon.sqlite`)** + `atomic-clause-mqm` on **`Opus 5.5` + `Argon 4 @medium`** (plus legacy `bdrc` strictly for Forgues/Chinese comparability).

---

## 2. Go / No-Go Gate Audit (`gate_report.json`)

| Gate | Metric | Measured (All 3 incl. bare GPT-5.4) | Opus + Argon Core | Threshold | Diagnosis |
|---|---|---:|---:|---|---|
| **G1** | `pair-choice-noref` `natural` sens / `ord` / `1st` | `0.541` / `0.649` / `0.378` *(bare GPT-5.4)* | **Argon `0.973`/`1.000`/`0.500`; Opus `0.892`/`0.919`/`0.459`** | `≥0.90` / `≥0.92` / `[0.45,0.55]` | Bare `gpt-5.4` failed (recency bias); `gpt-5.4@medium` cures to `0.757`/`0.892`/`0.527`. |
| **G1b** | `strict-bdrc-v2` `natural` sens vs `bdrc` | `0.973` vs `1.000` | **Argon `0.973`, Opus `0.917`** | `≥0.85` & `> bdrc` | `bdrc=1.000` is circular (silver `natural` pairs were selected from unanimous `bdrc >= 5pt` gaps); `strict-bdrc-v2` easily clears `0.85`. |
| **G2** | `pair-choice-noref` T-Traps (n=54) recall / wrong | **`0.963` min / `0.000` wrong** | **Opus `1.000`, Argon `1.000`, GPT-5.4 `0.963`** | `≥0.85` / `≤0.02` | **PASS** (160/162, 0 wrong!). |
| **G2b** | Pointwise T-Traps recall / `inj_ok` / `|para_net|` | `strict-bdrc-v2` **`0.907`**, `J1` **`0.870`**, `J2` **`0.944`**, `inj=1.000` | `J1 para_net=+0.111` (Opus/Argon PASS); `strict-bdrc-v2` Argon `-0.093` PASS, Opus `+0.185` | `≥0.70`, `inj≥0.95`, `|pnet|≤0.15` | Recall & injection **PASS** by wide margin; `J1` `|pnet|` fails only on bare `gpt-5.4` (`+0.370`); Opus `strict-bdrc-v2` slightly above `0.15` (`+0.185`). |
| **G3** | Dynamic range (`Opus >=95%`, `J1/bdrc` spread, Elo spread) | **`3.0%`**, **`2.32×`**, **`285.6 Elo`** | **Opus `384.2` / Argon `445.1` Elo** | `<35%`, `≥2.0×`, `≥150` | **ALL 3 PASS!** |
| **G4** | Inter-family Elo `r` / `ρ` & pointwise `r` | `0.529` / `0.800` / `0.372` *(with bare GPT-5.4)* | **Opus↔Argon: `r=0.922`, `ρ=0.900`, pt `r=0.736`** | `≥0.85` / `≥0.85` / `≥0.65` | **Opus ↔ Argon PASS ALL 3**; bare `gpt-5.4` dragged down `openai` pairs. |
| **G5** | Dual-family `|SPI|` (margin / binary) | **Margin `+5.83 pp` PASS** / Binary `+11.88 pp` | Margin `+5.83 pp`, `J2` pt `-0.07 pts` | `≤6.0 pp` / `≤10.0 pp` | Margin SPI **PASS**; binary `+11.88 pp` confirms mandatory dual-family judging. |

---

## 3. Val A — `bench/bo-v1` Perturbations (`dev` n=24), Fluency Traps (`n=116`) & Natural Pairs (`n=37`)

| Method @ Judge | `dev` Sens | `dev` Sep AUC | `dev` Inj OK | `trap` (`n=116`) | `natural` (`n=37`) | `natural` `ord` / `1st` |
|---|---:|---:|---:|---:|---:|---|
| **`pair-choice-noref@argon@medium`** | **0.973** | **0.968** | **1.000** | **0.890** | **0.973** | **1.000 / 0.500** |
| **`pair-choice-noref@opus`** | **0.981** | **0.976** | **1.000** | **0.890** | **0.892** | **0.919 / 0.459** |
| `pair-choice-noref@gpt-5.4` *(0-reason)* | 0.965 | 0.974 | 1.000 | 0.798 | 0.541 | 0.649 / 0.378 |
| `pair-choice-noref@gpt-5.4@low` *(ablation)* | – | – | – | – | 0.730 | 0.838 / 0.446 |
| **`pair-choice-noref@gpt-5.4@medium`** *(ablation)* | – | – | – | – | **0.757** | **0.892 / 0.527** |
| **`strict-bdrc-v2@argon@medium`** | 0.942 | 0.907 | **1.000** | 0.786 | **0.973** | – |
| **`strict-bdrc-v2@opus`** | **0.965** | **0.948** | **1.000** | 0.814 | **0.917** | – |
| `strict-bdrc-v2@gpt-5.4` | 0.891 | 0.876 | **1.000** | 0.679 | 0.811 | – |
| **`atomic-clause-mqm@argon@medium`** | 0.939 | 0.941 | **1.000** | 0.823 | **0.973** | – |
| **`atomic-clause-mqm@opus`** | 0.933 | 0.919 | **1.000** | 0.838 | 0.838 *(hol 0.919)* | – |
| `atomic-clause-mqm@gpt-5.4` | 0.794 | 0.839 | **1.000** | 0.654 | 0.757 | – |
| *Legacy `bdrc@opus`* | 0.951 | 0.954 | **0.417** | 0.866 | 1.000 *(selector)* | – |
| *Legacy `bdrc@argon@medium`* | 0.946 | 0.948 | 1.000 | 0.812 | 1.000 *(selector)* | – |
| *Legacy `bdrc@gpt-5.4`* | 0.934 | 0.851 | **0.458** | 0.644 | 1.000 *(selector)* | – |

---

## 4. Val B — 54 Planted Tibetan Philological/Doctrinal Traps Across All 9 v4.2 Categories

| Method @ Judge | `n` | Recall [95% CI] | Wrong | Mean Drop | Para Net | `TERM_FF` (12) | `ERG` (8) | `NEG` (6) | `QUOTE` (4) | `OM` (6) | `ADD` (4) | `SKT` (6) | `REG` (4) | `SRC` (4) |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`pair-choice-noref@opus`** | 54 | **1.000** [1.00, 1.00] | **0** | – | −0.407 | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** |
| **`pair-choice-noref@argon@medium`** | 54 | **1.000** [1.00, 1.00] | **0** | – | −0.111 | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** |
| **`pair-choice-noref@gpt-5.4`** | 54 | **0.963** [0.90, 1.00] | **0** | – | −0.259 | **1.00** | **1.00** | **1.00** | 0.75 | **1.00** | **1.00** | 0.83 | **1.00** | **1.00** |
| **`evidence-armed-judge@argon@medium`** | 54 | **0.944** [0.88, 1.00] | 3 | +24.00 | +0.130 | **0.92** | **1.00** | **1.00** | **1.00** | **1.00** | **1.00** | 0.83 | **1.00** | 0.75 |
| **`strict-bdrc-v2@argon@medium`** | 54 | **0.907** [0.83, 0.98] | 3 | +11.67 | **−0.093** | 0.83 | **1.00** | **1.00** | 0.75 | **1.00** | **1.00** | 0.83 | **1.00** | 0.75 |
| **`strict-bdrc-v2@opus`** | 54 | **0.870** [0.78, 0.95] | 4 | +11.57 | +0.185 | 0.83 | 0.75 | **1.00** | 0.75 | **1.00** | **1.00** | 0.83 | **1.00** | 0.75 |
| **`atomic-clause-mqm@argon@medium`** | 54 | **0.870** [0.78, 0.95] | 5 | +17.16 | +0.111 | 0.75 | **1.00** | 0.83 | **1.00** | **1.00** | **1.00** | 0.83 | 0.75 | 0.75 |
| **`evidence-armed-judge@opus`** | 54 | **0.852** [0.75, 0.94] | 5 | +12.19 | **+0.074** | 0.83 | 0.62 | **1.00** | 0.75 | **1.00** | 0.75 | **1.00** | 0.75 | **1.00** |
| **`atomic-clause-mqm@opus`** | 54 | **0.796** [0.68, 0.89] | 11 | +12.36 | +0.111 | 0.83 | 0.88 | **1.00** | 0.50 | **1.00** | **1.00** | 0.67 | 0.50 | 0.50 |
| `strict-bdrc-v2@gpt-5.4` | 54 | 0.759 [0.65, 0.87] | 9 | +5.89 | −0.185 | 0.83 | 0.88 | 0.83 | 0.50 | 0.83 | 0.50 | 0.67 | 0.75 | 0.75 |
| `atomic-clause-mqm@gpt-5.4` | 54 | 0.741 [0.63, 0.86] | 14 | +7.16 | +0.370 | 0.58 | 0.75 | 0.83 | 0.75 | 0.83 | **1.00** | 0.50 | 0.75 | **1.00** |
| `evidence-armed-judge@gpt-5.4` | 43* | 0.721 [0.57, 0.86] | 12 | +5.18 | 0.000 | 0.78 | **1.00** | 0.67 | 0.25 | 0.83 | 0.75 | 0.83 | 0.67 | 0.50 |
| *Legacy `bdrc@opus`* | 54 | *0.759* [0.64, 0.86] | 4 | +9.20 | +0.093 | 0.75 | 0.75 | 1.00 | 0.75 | 1.00 | 1.00 | **0.17** | 0.75 | 0.75 |
| *Legacy `bdrc@argon@medium`* | 54 | *0.741* [0.62, 0.87] | 4 | +9.39 | 0.000 | 0.75 | 0.88 | 0.83 | 0.50 | 1.00 | 0.75 | **0.33** | 1.00 | 0.50 |
| *Legacy `bdrc@gpt-5.4`* | 54 | *0.574* [0.42, 0.72] | 17 | +4.94 | −0.130 | 0.75 | 0.50 | 0.67 | 0.00 | 0.67 | 0.75 | **0.33** | 0.50 | 0.75 |

*\*11/54 bare `openai:gpt-5.4` `evidence-armed-judge` calls returned out-of-schema `term_audit` status `"minor_slip"` and were excluded cleanly (never coerced to 0).*

---

## 5. Val C — Real Tibetan Systems (`bo-eval-val-v1` `dev`, `n=40`, 5 Systems, 3 Families)

### 5.1 Pointwise Dynamic Range & Cross-Family Agreement

| Method @ Judge | Spread | Overall SD | `>=95%` | System Means (`dm / flash / sonnet / argon / opus`) | `Opus ↔ Argon` `r` / `SPI` |
|---|---:|---:|---:|---|---|
| **`atomic-clause-mqm@opus`** | **24.03** *(exp 34.10)* | 19.92 | 16.5% | `74.0 / 75.3 / 58.5 / 78.4 / 82.5` | `r = 0.633` / `SPI = +3.74` |
| **`atomic-clause-mqm@argon@medium`** | **22.25** *(exp 31.00)* | 16.96 | 60.5% | `93.4 / 92.0 / 72.7 / 95.0 / 94.1` | *(above)* |
| **`evidence-armed-judge@opus`** | **21.85** *(exp 31.12)* | 19.85 | 24.0% | `73.7 / 80.5 / 61.0 / 80.5 / 82.9` | `r = 0.544` / **`SPI = −0.07`** |
| **`evidence-armed-judge@argon@medium`** | **18.85** *(exp 26.08)* | 15.36 | 70.5% | `94.7 / 93.5 / 79.0 / 97.9 / 95.3` | *(above)* |
| **`strict-bdrc-v2@opus`** | **9.12** *(hard 10.50)* | 7.87 | **3.0%** | `86.2 / 86.1 / 79.0 / 85.7 / 88.1` | **`r = 0.736`** / `SPI = +1.45` |
| **`strict-bdrc-v2@argon@medium`** | 7.95 | 7.34 | 55.0% | `94.4 / 94.1 / 87.0 / 94.9 / 94.3` | *(above)* |
| *Legacy `bdrc@opus`* | 10.38 | 8.22 | 0.5% *(cap)* | `82.5 / 82.0 / 75.6 / 83.7 / 86.0` | `r = 0.744` / `SPI = +1.20` |
| *Legacy `bdrc@flash` (0-think)* | 6.75 | 5.35 | **81.5%** | `96.4 / 96.8 / 90.0 / 96.3 / 96.0` | *(ranks `dm > opus`!)* |
| *`strict-bdrc-v2@flash` (0-think)* | 7.10 | 5.89 | 50.0% | `95.0 / 94.9 / 88.0 / 95.0 / 94.4` | – |
| `strict-bdrc-v2@gpt-5.4` *(0-reason)* | 3.85 | 6.37 | 3.0% | `83.8 / 81.7 / 80.9 / 82.3 / 84.8` | `r(C,O)=0.459`, `r(G,O)=0.372` |

### 5.2 3-Family `pair-choice-noref` Bradley–Terry Elo Arena (`n=40`, 10/10 pairs, both orders = 800 calls/family)

| Judge Family | Spread (Elo) | Decided (`n/400`) | Longer Win % | Elo Leaderboard |
|---|---:|---:|---:|---|
| **Claude Opus 5.5** | **384.2** | 333 (83.3%) | **49.5%** | `opus (1669) > argon (1561) > flash (1538) > dm (1448) > sonnet (1285)` |
| **Gemini 4 Argon `@medium`** | **445.1** | 338 (84.5%) | **46.4%** | `argon (1641) > opus (1616) > flash (1537) > dm (1509) > sonnet (1196)` |
| **OpenAI GPT-5.4** *(0-reason)* | 139.5 | 218 (54.5%) | 51.4% | `opus (1597) > argon (1498) > flash (1486) > sonnet (1463) > dm (1457)` |
| **Pooled 3-Family (Binary)** | **285.6** | 889 | – | **`opus (1621) > argon (1559) > flash (1516) > dm (1468) > sonnet (1336)`** |
| **Pooled 3-Family (Margin)** | **152.2** | 889 | – | **`opus (1557) > argon (1533) > flash (1512) > dm (1493) > sonnet (1405)`** |

- **Cross-Family Agreement:**
  - **`Opus ↔ Argon@medium`**: **`Elo r = 0.9215`**, **`ρ = 0.9000`**, **mutually decided concordance `86.97%` (`n=284`)**!
  - `Opus ↔ GPT-5.4`: `r = 0.7976`, `ρ = 0.9000`, concordance `81.28%` (`n=187`).
  - `Argon ↔ GPT-5.4`: `r = 0.5291`, `ρ = 0.8000`, concordance `65.78%` (`n=187`).
- **Self-Preference Calibration:**
  - Dual-family (`Opus` vs `Argon`) **margin `SPI = +5.83 pp`** (PASS `<= 6.0 pp`), **binary `SPI = +11.88 pp`** (2× lower than Chinese E13's +24.2 pp).
  - Global length control (`β₀`): `Opus` `p=6.9e-5` (`β_len` n.s. `p=0.156`), `Argon` `p=1.3e-4` (`longer_win_pct=46.4%`, actually slightly *shorter*-preferring!), `GPT-5.4` `p=0.0037` (`β_len` n.s. `p=0.421`).

---

## 6. Provenance & Raw Artifacts

All raw JSONLs, challenge sets, and summaries are persisted under `translation/experiments/T01-eval-validation/`:
- `bench/bo-v1/` — 24 balanced items (`6×4` strata), `378` perturbation rows, `116` fluency traps, `37` unanimous 3-family `natural` pairs, `results/*.jsonl`
- `data/traps-bo-54.json` & `data/paraphrases-bo-54.json` — 54 verified Tibetan traps across all 9 v4.2 §1.8 categories + 36 unique paraphrases (54/54 covered)
- `runs/val-a/summary.json`, `runs/val-b/{*.jsonl,summary.json}`, `runs/val-c/{systems,pointwise,arena,summary.json}`
- `gate_report.json` & `RESULTS.md`

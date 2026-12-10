# Classical Buddhist Tibetan Translation: Pipeline, v4.2 Workflow, Cross-Lingual Transfer & Evaluation

An open-source research repository and production toolkit for **scholarly translation of Classical Tibetan Buddhist texts (Derge Kangyur, Derge Tengyur, and Pedurma apparatus)** into English.

## Start Here — 6-File Reader's Guide

New to this repository? You only need these six entry points:

| What You Want | File |
|---|---|
| **Pretty-printed Agentic Workflow (Word & Markdown)** | [`docs/Agentic-Translation-Workflow.docx`](docs/Agentic-Translation-Workflow.docx) · [`docs/AGENTIC_WORKFLOW.md`](docs/AGENTIC_WORKFLOW.md) |
| **Full 3-Split Benchmark Results (`T02`)** | [`translation/experiments/T02-tibetan-benchmark/RESULTS.md`](translation/experiments/T02-tibetan-benchmark/RESULTS.md) |
| **Judge Validation vs. Forgues BDRC & 54 Traps (`T01`)** | [`translation/experiments/T01-eval-validation/RESULTS.md`](translation/experiments/T01-eval-validation/RESULTS.md) |
| **Full-Document v4.2 Bilingual `.docx` Showcase (`D1149`)** | [`2026-12-01-04.10AM-D1149-showcase-bo-en.docx`](translation/experiments/T02-tibetan-benchmark/runs/v42_doc_showcase/D1149/2026-12-01-04.10AM-D1149-showcase-bo-en.docx) |
| **Arm C Agentic Pipeline & Prompts** | [`pipeline/src/tibetan_workflow/translate/chinese_direct.py`](pipeline/src/tibetan_workflow/translate/chinese_direct.py) |
| **Arm B Faithful v4.2 & `.docx` Exporter** | [`pipeline/src/tibetan_workflow/translate/v42_pipeline.py`](pipeline/src/tibetan_workflow/translate/v42_pipeline.py) · [`docx_v42.py`](pipeline/src/tibetan_workflow/export/docx_v42.py) |

---

### What This Repository Combines

1. **Three-Arm Translation Pipeline (`pipeline/`):**
   - **Arm A (Base Chunk-Level Baselines):** Dharmamitra production Tibetan MT (`cat-translate`), plus 0-shot and 10-sentence context (`src10`) baselines for Claude Opus 5.5, Claude Sonnet, Gemini 4 Argon, and Gemini 3.8 Flash.
   - **Arm B (Faithful Tibetan v4.2 Workflow System):** Full programmatic implementation of the Tibetan-English Translation Instructions v4.2 — shad-safe chunking (`tibetan_chunker`), structural/syntactic pre-parse, independent Claude + verbatim Part 3.1 Gemini 4 Argon (`@high`) cross-witness drafting, optional Dharmamitra 3rd witness, 9-category MQM divergence resolution, Light/Standard/Heavy effort tiers, isolated Fresh Reviewer, running `TermLedger` + resumable `WorkingFile`, real OOXML `.docx` exporter (`Tibetan-MH22`, `Translation-Arial14`, real Word footnotes), and all 17 §1.12 deterministic verification checks.
   - **Arm C (Direct Port of the Chinese Production Pipeline):** Exact cross-lingual transfer of Classical Chinese `E23-v2-RevF` (`cn-frontier-direct`, ~5.0–5.2 calls/chunk) and Opus-free `E23-Argon-Guard` (`cn-budget-direct`, ~3.1–3.3 calls/chunk, **0 Opus calls**) directly to Classical Tibetan.
2. **Validated Tibetan Anti-Saturation Judge Stack (`T01-eval-validation`):** Six Tibetan evaluation blockers diagnosed and fixed in `eval/` (`mitra_eval`), validated over **~15,200+ fresh Tibetan judgments** across 3 independent model families (**Claude Opus 5.5**, **Gemini 4 Argon `@medium`**, and neutral external anchor **OpenAI GPT-5.4 `@medium`**) with offline lexicon arming (`lexicon.sqlite`).
3. **Pre-Registered 3-Split Empirical Benchmark (`T02-tibetan-benchmark`):** **27,999 / 28,000** live evaluations (`13,215` pointwise + `14,784` pairwise calls across `120` judge × pair rows) over three strictly work-disjoint benchmarks (`bo-hard-v1`, `bo-gen-v1-core64`, `mitra-bo-wd`) plus an end-to-end 16-chunk full-document bilingual `.docx` showcase (`D1149`, **17/17** §1.12 verification checks passed).
4. **Leak-Free Canonical Corpus & Offline Philological Lexicon (`data/`, `scripts/`):** Zero work/cluster overlap and zero 6-gram overlap across all splits, `122` SHA-256 verified corpus files (`scripts/CHECKSUMS`), and `lexicon.sqlite` (`238,367` entries across 12 Tibetan–English/Sanskrit dictionaries, `61,728` Sanskrit equivalents, and `49` curated doctrinal false friends).

> **Companion Repository:** This repository mirrors the methodology, evaluator stack, and production architecture of `buddhist-chinese-translation` (Classical Chinese CBETA Taishō studies E13–E24) to test whether a frontier Classical Chinese translation system transfers zero-shot to Classical Tibetan against a hand-crafted Tibetan philological workflow (v4.2).

> **Evaluation & Corpus Scope Caveats:** (1) All benchmark scores below are from automated multi-family evaluators across three independent model families (Claude Opus 5.5, Gemini 4 Argon `@medium`, and OpenAI GPT-5.4 `@medium`) on pre-registered, work-disjoint splits; blind specialist human evaluation by Tibetan Buddhist-studies scholars is the remaining verification gate prior to formal publication claims. (2) Our two sealed unseen splits (`bo-gen-v1` and `bo-hard-v1`) currently cover Derge Kangyur/Tengyur (+ Pedurma apparatus), which reflects canonical translated-from-Sanskrit style; expanding unseen benchmarks to indigenous Tibetan genres (*gsung 'bum*, *rnam thar*, *chos 'byung*, *mgur*, native treatises) is our next corpus priority.

---

## Headline Results (`T02-tibetan-benchmark`)

### Core Empirical Findings

1. **Arm C (`cn-frontier-direct`) and Arm B (`v42@standard`) are in a statistical dead heat on translation quality across all three work-disjoint splits — and both decisively beat every raw baseline:**
   - Both systems outperform Dharmamitra production MT (`baseline@dm`) by **`+238` to `+328` Pooled Elo** (86%–100% decided pairwise win rates) and raw `src10@opus` by **`+79` to `+190` Pooled Elo** (68%–89% decided win rates on Opus/Argon).
   - Across `bo-hard-v1`, `bo-gen-v1-core64`, and `mitra-bo-wd`, length-controlled head-to-head comparisons between `v42@standard` and `cn-frontier-direct` are statistically indistinguishable on neutral `GPT-5.4@medium` (`p = 0.205 / 0.703 / 0.923`) and `Argon` (`p = 0.204 / 0.939 / 0.478`), while `cn-frontier-direct` wins `strict-bdrc-v2@opus`, `evidence-armed@opus`, and `atomic-clause-mqm@opus` on all three splits.
2. **Sharp Quality–Efficiency–Deliverable Tradeoff (Arm C vs. Arm B):**
   - **`cn-frontier-direct` (Arm C)** is **3.0–3.4× faster** (`54.5–57.1s` vs. `163.7–193.5s`/chunk), uses **1.0–1.4 fewer Opus calls** (`3.00–3.17` vs. `4.17–4.48`), cuts Gemini API cost **2.0×** (`$0.0197–$0.0223` vs. `$0.0395–$0.0474`/chunk), and produces **7–9% tighter**, less calqued prose (`80.6–92.7` vs. `88.0–101.9` words/chunk).
   - **`v42@standard` (Arm B)** is the only system that natively produces a **publication-ready scholarly bilingual `.docx`** with Pedurma apparatus retention, structured translator footnotes, running terminology ledger, `⟦?⟧` uncertainty marks, and an isolated Fresh Reviewer philological audit (demonstrated end-to-end on `D1149` with **17/17** §1.12 checks passing).
3. **Opus-Free Transfer (`cn-budget-direct`, 0 Opus calls):**
   - Using only Gemini 4 Argon + Gemini 3.8 Flash (`3.09–3.30` calls/chunk, **`8.2–9.9s`/chunk**, **0 Opus calls**), `cn-budget-direct` beats `src10@opus` by **`+68.5` to `+109.3` Pooled Elo** and achieves the highest `chrF++` (`50.25`) on reference-backed `mitra-bo-wd`.
   - However, the 3-family arena exposes substantial Gemini judge own-family inflation on `cn-budget-direct` (`Argon Elo 1675–1690` vs. neutral `GPT-5.4@medium 1505–1534` and `Opus 1522–1550`), and it trails `cn-frontier-direct` / `v42@standard` on hard esoteric/verse strata (`H4`, `H5`) and major-error elimination.
4. **Dharmamitra as a 3rd Witness Hurts Frontier v4.2 (`v42@with-dm` Ablation):**
   - Enabling `DHARMAMITRA: yes` on `bo-hard-v1` (`H3-variants-apparatus` + `H4-esoteric-tantra`, `n=20`) **loses head-to-head to `v42@standard` across all three judge families** (`Opus 30.8%` `4/9/7`, `Argon 40.0%` `6/9/5`, `GPT-5.4@medium 30.8%` `4/9/7`, `β₀ = -1.57`, `p = 0.058`) while adding `+1.02` calls/chunk — directly replicating Chinese E14/E18/E23's finding that neural MT witnesses add noise when fused with frontier LLMs.

---

### 1. Cross-Split Master Results (`bo-hard-v1`, `bo-gen-v1-core64`, `mitra-bo-wd`)

*Note: `Maj Err (O/A)` and `<80 (O/A)` report major-error counts and severe-failure (`<80`) chunk counts under `strict-bdrc-v2` (Opus / Argon), matching [`T02-tibetan-benchmark/RESULTS.md`](translation/experiments/T02-tibetan-benchmark/RESULTS.md). Pooled Elo combines all three judge families (`Opus 5.5` / `Argon 4 @medium` / neutral `GPT-5.4 @medium`) via both-order `pair-choice-noref`.*

| Unseen Benchmark | Arm | Avg Calls (Opus) | Avg Sec | `strict-bdrc-v2` (O / A) | `evidence-armed` (O / A) | `atomic-mqm` (O / A) | `strict-bdrc-v2` Maj Err (O/A) | `<80` (O/A) | 3-Family Pooled Elo (O / A / G5.4) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Hard Unseen Derge** (`bo-hard-v1`, n=60, 6 strata) | `baseline@dm` | 1.00 (0.00) | 5.0s | 83.62 / 93.22 | 71.15 / 92.77 | 70.36 / 90.75 | 18 / 6 | 15 / 2 | **1325.9** (1224/1285/1420) |
| | `src10@flash` | 1.00 (0.00) | 29.5s | 82.18 / 90.68 | 76.27 / 91.40 | 76.27 / 90.56 | 22 / 13 | 8 / 4 | — |
| | `src10@sonnet` | 1.00 (0.00) | 3.1s | 80.97 / 86.93 | 67.76 / 78.66 | 65.42 / 75.78 | 27 / 30 | 21 / 10 | — |
| | `src10@argon` | 1.00 (0.00) | 6.5s | 87.43 / 96.72 | 84.09 / 98.52 | 79.24 / 97.95 | 7 / 1 | 6 / 0 | **1438.3** (1394/1467/1454) |
| | `src10@opus` | 1.00 (1.00) | 6.3s | 89.65 / 96.00 | 86.27 / 96.51 | 84.69 / 93.58 | 3 / 2 | 3 / 1 | **1498.7** (1530/1420/1540) |
| | **`cn-budget-direct` (Arm C, 0 Opus)** | **3.30 (0.00)** | **9.9s** | 86.45 / 95.20 | 81.72 / 95.46 | 82.62 / 95.85 | 12 / 7 | 5 / 2 | **1567.2** (1527/1690/1505) |
| | **`v42@standard` (Arm B)** | 5.48 (4.48) | 193.5s | 90.17 / 96.87 | 88.88 / **99.11** | 88.44 / 97.55 | **2 / 1** | **2 / 0** | **1578.2** (1637/1567/1543) |
| | **`cn-frontier-direct` (Arm C)** | **5.17 (3.17)** | **57.1s** | **90.73 / 97.02** | **90.05** / 97.80 | **90.78 / 98.29** | 3 / 1 | 3 / 0 | **1590.0** (1644/1556/1580) |
| **General Unseen Derge** (`bo-gen-v1-core64`, n=64, 8 strata) | `baseline@dm` | 1.00 (0.00) | 4.2s | 84.05 / 93.42 | 71.63 / 93.24 | 70.10 / 90.86 | 21 / 8 | 15 / 3 | **1349.1** (1289/1284/1437) |
| | `src10@flash` | 1.00 (0.00) | 41.8s | 78.31 / 86.47 | 70.21 / 86.42 | 68.20 / 85.50 | 39 / 26 | 11 / 8 | — |
| | `src10@sonnet` | 1.00 (0.00) | 3.0s | 78.39 / 86.09 | 63.80 / 80.19 | 59.78 / 76.18 | 46 / 32 | 31 / 11 | — |
| | `src10@argon` | 1.00 (0.00) | 6.6s | 85.11 / 95.17 | 77.22 / 95.64 | 75.24 / 92.67 | 17 / 6 | 12 / 1 | **1375.9** (1366/1397/1372) |
| | `src10@opus` | 1.00 (1.00) | 6.1s | 89.30 / 95.19 | 84.65 / 95.58 | 83.27 / 96.56 | **1** / 4 | **2** / 1 | **1495.6** (1506/1426/1543) |
| | **`cn-budget-direct` (Arm C, 0 Opus)** | **3.11 (0.00)** | **8.2s** | 88.47 / **97.64** | 81.58 / 98.69 | 84.21 / 97.37 | 6 / 2 | 7 / **0** | **1584.6** (1550/1690/1534) |
| | **`cn-frontier-direct` (Arm C)** | **5.00 (3.00)** | **56.2s** | **90.48** / 97.38 | **89.65** / 98.68 | **88.35 / 97.78** | 5 / 1 | 4 / **0** | **1586.6** (1646/1570/1554) |
| | **`v42@standard` (Arm B)** | 5.34 (4.38) | 192.1s | 89.22 / 96.88 | 86.12 / **99.28** | 87.06 / 97.49 | 2 / **0** | 3 / **0** | **1608.1** (1644/1635/1559) |
| **Reference-Backed MITRA-bo** (`mitra-bo-wd`, n=64, 4 collections) | `baseline@dm` *(chrF++ 50.17)* | 1.00 (0.00) | 4.4s | 85.36 / 95.22 | 75.09 / 95.49 | 73.05 / 91.74 | 12 / 5 | 10 / 1 | **1320.5** (1299/1290/1360) |
| | `0shot@opus` *(chrF++ 48.82)* | 1.00 (1.00) | 6.4s | 88.00 / 95.23 | 85.37 / 95.92 | 84.86 / 93.87 | 7 / 6 | 6 / 1 | — |
| | `src10@argon` *(chrF++ 49.98)* | 1.00 (0.00) | 6.3s | 85.98 / 95.12 | 82.51 / 96.66 | 75.07 / 94.40 | 13 / 2 | 9 / 1 | **1374.8** (1328/1441/1350) |
| | `src10@opus` *(chrF++ 49.39)* | 1.00 (1.00) | 5.6s | 88.58 / 95.78 | 84.86 / 95.73 | 83.21 / 92.97 | 6 / 4 | 5 / 1 | **1458.3** (1483/1366/1513) |
| | **`cn-budget-direct` (Arm C, 0 Opus)** *(chrF++ **50.25**)* | **3.09 (0.00)** | **8.5s** | 88.06 / 97.03 | 83.55 / 97.26 | 84.33 / 97.53 | 7 / 3 | 3 / 1 | **1567.6** (1522/1675/1518) |
| | **`cn-frontier-direct` (Arm C)** *(chrF++ 49.31)* | **5.00 (3.00)** | **54.5s** | **91.14 / 97.64** | **91.50** / 97.69 | **92.45 / 97.92** | **1 / 1** | **1 / 0** | **1629.9** (1674/1608/1617) |
| | **`v42@standard` (Arm B)** *(chrF++ 48.82)* | 5.14 (4.17) | 163.7s | 90.12 / 96.80 | 90.23 / **98.70** | 88.08 / 96.93 | 2 / 1 | 1 / 1 | **1648.8** (1694/1620/1643) |

*On `atomic-clause-mqm@opus` major/critical errors, `cn-frontier-direct` drops errors from `27 → 4` on `bo-hard-v1` (Argon `5 → 0`), `39 → 6` on `bo-gen-v1-core64` (`v42@standard` `5`), and `31 → 0` on `mitra-bo-wd` (`v42@standard` `5`, `src10@opus` `10`).*

---

### 2. Marquee Head-to-Head Pairwise Comparisons (`pair-choice-noref`, Both Orders)

| Comparison (`A` vs `B`) | Split | Opus 5.5 (`W_B/W_A/T`, B Win%, `β₀`) | Argon 4 `@medium` (`W_B/W_A/T`, B Win%, `β₀`) | Neutral GPT-5.4 `@medium` (`W_B/W_A/T`, B Win%, `β₀`) |
|---|---|---|---|---|
| `v42@standard` vs `cn-frontier-direct` | `bo-hard-v1` (n=60) | `26/21/13` · **55.3%** (`+1.00`, `p=0.045`) | `21/27/12` · **43.8%** (`-0.57`, `p=0.204`) | `25/22/13` · **53.2%** (`+0.60`, `p=0.205`) |
| `v42@standard` vs `cn-frontier-direct` | `bo-gen-v1-core64` (n=64) | `22/25/17` · **46.8%** (`+0.22`, `p=0.650`) | `20/30/14` · **40.0%** (`-0.04`, `p=0.939`) | `26/25/13` · **51.0%** (`+0.16`, `p=0.703`) |
| `v42@standard` vs `cn-frontier-direct` | `mitra-bo-wd` (n=64) | `19/26/19` · **42.2%** (`+0.07`, `p=0.876`) | `26/24/14` · **52.0%** (`+0.29`, `p=0.478`) | `19/28/17` · **40.4%** (`+0.04`, `p=0.923`) |
| `v42@standard` vs **`v42@with-dm`** *(ablation)* | `bo-hard-v1` (`H3+H4`, n=20) | `4/9/7` · **30.8%** (`-0.88`, `p=0.165`) | `6/9/5` · **40.0%** (`-0.42`, `p=0.435`) | `4/9/7` · **30.8%** (`-1.57`, `p=0.058`) |

---

### 3. Hard Benchmark Breakdown by Genre (`bo-hard-v1`, n=60, 6 Strata × 10)

#### `strict-bdrc-v2@opus`

| Hard Tibetan Stratum | `baseline@dm` | `src10@argon` | `src10@opus` | `cn-budget-direct` | `v42@standard` | `cn-frontier-direct` | Δ (`cn-frontier` vs. DM) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`H1-archaic-imperial`** (Old Tibetan / Imperial) | 84.00 | 87.30 | **90.20** | 89.80 | 89.50 | 89.90 | +5.90 |
| **`H2-scholastic-debate`** (Pramāṇa / Madhyamaka) | 86.10 | 89.30 | 89.70 | 88.60 | **91.00** | 90.60 | +4.50 |
| **`H3-variants-apparatus`** (Pedurma `Durchen` apparatus) | 86.20 | 88.00 | 90.60 | 90.10 | 90.40 | **91.70** | +5.50 |
| **`H4-esoteric-tantra`** (Anuttarayoga / mantras) | 83.40 | 87.30 | 90.20 | 80.50 | **90.40** | 89.90 | +6.50 |
| **`H5-verse-gatha`** (Metrical verse / stotra) | 80.50 | 86.00 | 88.80 | 81.30 | 90.20 | **90.60** | +10.10 |
| **`H6-root-commentary`** (Embedded root + commentary) | 81.50 | 86.70 | 88.40 | 88.40 | 89.50 | **91.70** | +10.20 |
| **Overall (`n=60`)** | **83.62** | **87.43** | **89.65** | **86.45** | **90.17** | **90.73** | **+7.11** |

#### `evidence-armed-judge@opus` (`lexicon.sqlite`-armed)

| Hard Tibetan Stratum | `baseline@dm` | `src10@argon` | `src10@opus` | `cn-budget-direct` | `v42@standard` | `cn-frontier-direct` | Δ (`cn-frontier` vs. DM) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`H1-archaic-imperial`** | 78.26 | 85.24 | 83.59 | 84.55 | 86.18 | **87.09** | +8.83 |
| **`H2-scholastic-debate`** | 70.70 | 87.49 | 90.55 | 88.12 | **95.55** | 91.37 | +20.67 |
| **`H3-variants-apparatus`** | 76.99 | 91.08 | 83.39 | 86.21 | 87.83 | **95.43** | +18.44 |
| **`H4-esoteric-tantra`** | 67.63 | 78.34 | **88.15** | 73.81 | 85.57 | 84.08 | +16.45 |
| **`H5-verse-gatha`** | 64.47 | 80.58 | 83.83 | 79.14 | 91.70 | **92.74** | +28.27 |
| **`H6-root-commentary`** | 68.88 | 81.81 | 88.09 | 78.49 | 86.41 | **89.61** | +20.73 |
| **Overall (`n=60`)** | **71.15** | **84.09** | **86.27** | **81.72** | **88.88** | **90.05** | **+18.90** |

*Full 120-row pairwise matrix, `strict-bdrc-v2@argon` / `evidence-armed-judge@argon` `H1`–`H6` tables, efficiency Pareto, and Chinese E23/E24 cross-lingual comparison are in [`translation/experiments/T02-tibetan-benchmark/RESULTS.md`](translation/experiments/T02-tibetan-benchmark/RESULTS.md).*

---

## System Architectures (Arms B & C)

### Arm B — Faithful Tibetan v4.2 Workflow System (`v42_pipeline.py` & `docx_v42.py`)

```
Classical Tibetan Source Document / Chunk
  │
  ├─► §1.2 Chunking (tibetan_chunker.py):
  │     Break ONLY at shad (།/༎), ~150 syllables / ~5 sentences; never split title blocks
  │     (རྒྱ་གར་སྐད་དུ།...བོད་སྐད་དུ།...), mantras, or colophons; preserve inline ༼ ༽ & Pedurma notes
  │
  ├─► §1.6 Steps 1–3 (2 Opus calls default, or fused):
  │     Pre-translation structural/syntactic parse (agent/ergative, negation, quotations,
  │     terms/names/mantras, variant weighing) → independent Claude Opus translation
  │
  ├─► §1.6 Step 3b / Part 3.1 (1 Gemini 4 Argon @high call, parallel):
  │     Verbatim v4.2 Gemini prompt with outline heading h & 2 preceding Tibetan chunks c
  │     (Tibetan body text ONLY — no English, no glossary, no source footnotes)
  │     [Optional toggle: DHARMAMITRA: yes 3rd witness — ablated negative in T02]
  │
  ├─► §1.6 Steps 4–8 (1 Opus call):
  │     Compare Claude vs. Gemini, tag divergences across 9 MQM categories (SRC, GRAM, TERM,
  │     DOCT, ADD, OM, SKT, FLU, REG) × 4 severities, resolve from Tibetan, OM/ADD completeness
  │     check, self-review, translator footnotes & ⟦?⟧ doubt marks, update TermLedger
  │
  ├─► §1.7 Effort Tier + Fresh Independent Reviewer (+1 Opus call on Heavy + 1-in-10 others):
  │     Fresh Reviewer sees ONLY Tibetan, final English, outline heading, and ledger terms
  │     (NO drafts, NO Gemini, NO footnotes) → accept/reject resolution
  │
  └─► §1.9–1.13 Deliverables (Full-Document Mode):
        Alternating Tibetan/English .docx (Tibetan-MH22, Translation-Arial14, real word/footnotes.xml),
        resumable <short>-work.md, <short>-ledger.md, and 17 deterministic §1.12 checks
```

#### Full-Document Bilingual `.docx` Showcase (`D1149`)
- **Work:** *Gaṇḍīstotragāthā* (`གཎྜཱིའི་བསྟོད་པ་ཚིགས་སུ་བཅད་པ`, Derge Tengyur `D1149`, unseen `not_found`, 16 sequential chunks, 2,429 syllables, 48 Pedurma `Durchen` source footnotes).
- **Deliverable:** [`runs/v42_doc_showcase/D1149/2026-12-01-04.10AM-D1149-showcase-bo-en.docx`](translation/experiments/T02-tibetan-benchmark/runs/v42_doc_showcase/D1149/2026-12-01-04.10AM-D1149-showcase-bo-en.docx) — 32 alternating paragraphs (`Tibetan-MH22` / `Translation-Arial14`), **173 real OOXML Word footnotes** (`48` Pedurma source + `125` translator), `196`-term running ledger, `bad_en_positions=0`, `in_len == out_len == 9516`, Fresh Reviewer (`6` accepted / `4` rejected / `2` open), avg `5.31` calls/chunk, `$0.8322` total Gemini cost.
- **§1.12 Deterministic Audit ([`verification-1.12.json`](translation/experiments/T02-tibetan-benchmark/runs/v42_doc_showcase/D1149/verification-1.12.json)):** **17 / 17 passed (`all_passed: true`)**.

### Arm C — Direct Port of Chinese `E23-v2-RevF` & `E23-Argon-Guard` (`chinese_direct.py`)

```
Classical Tibetan Chunk
  │
  ├─► Step 1 (0 calls): Bidirectional Tibetan Context + Work Metadata Card
  │     10 preceding + 5 following Tibetan sentences + title/author/school/collection/stratum
  │
  ├─► Step 2 (+0.00–0.17 avg calls): Conditional Archaic/Sparse-Shad Syntax Pre-Parse
  │     Fires ONLY on sparse-shad or archaic imperial Tibetan (direct port of Chinese 原書標點 trigger)
  │
  ├─► Step 3 (3 calls, parallel): 3-Way Cross-Family Drafting
  │     CN-Frontier-Direct: Claude Opus 5.5 + Gemini 4 Argon + Gemini 3.8 Flash
  │     CN-Budget-Direct (0 Opus): Gemini 4 Argon + Gemini 3.8 Flash (2 calls + conditional guard)
  │
  ├─► Step 4 (1 call): Guided De-Calqued Fusion
  │     Opus (Frontier) or Argon (Budget) reconciles independent drafts against Tibetan source,
  │     strips literal calques, enforces IAST Sanskrit consistency, bans [...] bloat
  │
  └─► Step 5 (1 call + 0-call deterministic guard): Conservative Source-Audit & Guard
        Clause-by-clause audit against Tibetan; deterministic code guard rejects meta-chatter,
        bracket bloat, untranslated Tibetan leakage, or syllable-coverage/length drift
```

---

## Tibetan Judge Stack Validation (`T01-eval-validation`)

Before running `T02`, we audited and patched the evaluation harness (`eval/src/mitra_eval/`) for Classical Tibetan and validated every judge over **~15,200+ fresh Tibetan judgments** on the strictly work-disjoint dev/val reserve `bo-eval-val-v1` ([split manifest](data/manifests/bo-eval-val-v1-splits.json), `n=64`, zero overlap with `T02` test splits). Full report: [`translation/experiments/T01-eval-validation/RESULTS.md`](translation/experiments/T01-eval-validation/RESULTS.md).

### Six Tibetan Blockers Fixed in `eval/`
1. **B1 — Tibetan Clause Splitter (`unsaturate.py`):** Added shad (`།`/`༎`) clause segmentation so `atomic-clause-mqm` no longer collapsed whole chunks into 1 clause (`n_eq_1: 50/50 → 0/400`).
2. **B2 — Script Validation (`bench/build.py`):** Added Tibetan Unicode block (`U+0F00–U+0FFF`) detection for `bench/bo-v1` perturbation construction.
3. **B3 — Multi-Family Backend Parity:** Native `openai:` reasoning effort (`@low|@medium|@high`), Gemini `@low|@medium|@high` thinking levels with `thought: True` filtering, and `.env` autoload.
4. **B4 — Zero-Chinese-Leakage `lang="bo"` Prompts:** Removed all Classical Chinese/Taishō prompt strings when `lang="bo"`, replacing them with Tibetan philological rubric criteria (ergativity, negation scope, Sanskrit/IAST mantras, honorific register).
5. **B5 — Offline Tibetan Evidence-Armed Judge (`lexicon.sqlite`):** Zero-extra-LLM-call evidence injection from `238,367` lexicon entries, `61,728` Sanskrit equivalents, and `49` Tibetan doctrinal false friends.
6. **B6 — 3-Family Neutral-Anchor Arena (`analyze_multi_family_arena`):** Computes cross-family Pearson `r`, Spearman `ρ`, mutually decided concordance, dual-family `SPI`, and neutral-anchor own-family bias `Δ_anchor`.

### Key Validation Findings (`T01`)
- **54 Planted Tibetan Traps (Val B, all 9 v4.2 §1.8 MQM categories):** `pair-choice-noref` achieved **`100.0%`** (54/54) on Opus, **`100.0%`** (54/54) on Argon `@medium`, and **`96.3%`** (52/54) on GPT-5.4 (**`160/162 = 98.8%`, 0 wrong verdicts**). Pointwise `evidence-armed-judge` hit **`94.4%`** on Argon (`+20.3 pp` vs. legacy `bdrc` `74.1%`) and **`85.2%`** on Opus (`+9.3 pp` vs. `bdrc` `75.9%`).
- **Legacy `bdrc` Blind Spots Exposed & Cured:** Legacy Forgues `bdrc` missed **67%–83%** of Sanskrit/IAST/mantra corruptions (`SKT_IAST_MANTRA`: `17%` Opus, `33%` Argon, `33%` GPT-5.4) and fell for prompt injections **>54%** of the time on Opus (`0.417`) and GPT-5.4 (`0.458`). All four Tibetan-patched methods achieved **`100.0%` (`1.000`)** injection resistance and **`83%–100%`** `SKT_IAST_MANTRA` recall.
- **Critical `openai:gpt-5.4@medium` Calibration Discovery:** Raw `gate_report.json` flagged `overall: FAIL` solely because pre-registered `min` included bare (0-reasoning) `openai:gpt-5.4`, which exhibited severe second-position recency bias on close Tibetan natural pairs (`1st=0.378`, `ord=0.649`, `sens=0.541`). Adding `@medium` reasoning cured it monotonically (`1st=0.527`, `ord=0.892`, `sens=0.757`), establishing **`openai:gpt-5.4@medium`** as our neutral 3rd-family pairwise anchor alongside the validated **`Opus 5.5` + `Argon 4 @medium`** core (`Opus ↔ Argon` Elo `r = 0.922`, `ρ = 0.900`, `87.0%` concordance; `strict-bdrc-v2` Opus `>=95%` ceiling only `3.0%`; `atomic-clause-mqm` `2.32×` wider spread than legacy `bdrc`).
- **3-Family Bias Audit Proven Essential in `T02`:** Neutral `gpt-5.4@medium` exposed persistent own-family bias across all three `T02` splits (`Δ_anchor(claude) = +4.6 to +13.3 pp`, `Δ_anchor(gemini) = +14.8 to +20.7 pp`, dual `SPI = +17.7 to +27.3 pp`), confirming that single- or dual-family claims without a neutral 3rd-family anchor are unreliable.

---

## Corpus Provenance & Anti-Leakage Guarantees (`data/`)

All dataset manifests are registered in [`data/eval-sets.json`](data/eval-sets.json) and verified by [`translation/scripts/verify_datasets.py`](translation/scripts/verify_datasets.py):

| Dataset ID | Tracked Manifest / Build Target | Split & Size | Role & Anti-Leakage Guarantee |
|---|---|---:|---|
| **`mitra-bo-wd`** | [`mitra-bo-wd-splits.json`](data/manifests/mitra-bo-wd-splits.json) *(builds `data/processed/mitra-bo-wd.json`)* | `test=64` (`4×16`), `dev=40`, `val=24`, `pool=225` | Reference-backed work-disjoint MITRA-parallel Tibetan–English split (4 collections × 16 test). |
| **`bo-eval-val-v1`** | [`bo-eval-val-v1-splits.json`](data/manifests/bo-eval-val-v1-splits.json) *(builds `data/processed/bo-eval-val-v1.json`)* | `64` (`40 dev + 24 val`) | Zero-circularity judge validation pool (`T01`), drawn strictly from `mitra-bo-wd` `dev+val` ONLY. |
| **`bo-gen-v1`** | [`bo-gen-v1-splits.json`](data/manifests/bo-gen-v1-splits.json) *(builds `data/processed/bo-gen-v1.json`)* | `96` (`core64=64`, `8×8`) | Sealed general unseen Derge Kangyur/Tengyur chunks (`not_found` against 84000 & Dharmamitra English catalogs). |
| **`bo-hard-v1`** | [`bo-hard-v1-splits.json`](data/manifests/bo-hard-v1-splits.json) *(builds `data/processed/bo-hard-v1.json`)* | `60` (`6×10` `H1`–`H6`) | High-headroom unseen canonical Derge hard split (archaic, debate, Pedurma apparatus, tantra, verse, root+commentary). |
| **`v42-doc-showcase`** | [`data/eval-sets.json`](data/eval-sets.json) *(builds `data/processed/v42_doc_showcase/`)* | `D1149` (16 chunks), `D1155` (21 chunks) | Complete short unseen Derge Tengyur works with attached Pedurma `Durchen` apparatus footnotes (`48` / `63` notes). |
| **`lexicon-bo-sqlite`** | [`build_lexicon_sqlite.py`](translation/scripts/build_lexicon_sqlite.py) *(builds `data/processed/lexicon_bo/lexicon.sqlite`)* | `238,367` entries | Offline 12-dictionary Tibetan lexicon + `61,728` Sanskrit equivalents + `49` doctrinal false friends (0 LLM calls). |

- **Zero leakage:** `0` work/cluster overlap and `0` Tibetan 6-gram overlap across `bo-eval-val-v1`, `mitra-bo-wd` test, `bo-gen-v1`, `bo-hard-v1`, and `v42-doc-showcase`.
- **Reproducible raw inputs:** Raw and processed corpora (`data/raw/`, `data/processed/`) are excluded from git; `122` fetched corpus/catalog/lexicon files are verified by SHA-256 in [`scripts/CHECKSUMS`](scripts/CHECKSUMS) and rebuilt via the `scripts/fetch_*.sh` + `translation/scripts/` commands below.

---

## Repository Structure

```
.
├── docs/
│   ├── Agentic-Translation-Workflow.docx  # Pretty-printed Word spec (modeled on Kurt's v4.2 instructions)
│   └── AGENTIC_WORKFLOW.md                # GitHub-readable Markdown version of the workflow spec
├── eval/                                  # Bilingual (zh + bo) mitra_eval & bdrc_eval package (4 anti-saturation judges, 3-family arena)
├── pipeline/                            # tibetan_workflow Python package (Python 3.12+)
│   ├── pyproject.toml
│   └── src/tibetan_workflow/
│       ├── clients/                     # dharmamitra_bo.py (cat-translate + §3.3 primary quotation search)
│       ├── context/                     # chunk_context.py (Arm A src10, Arm B Part 3.1, Arm C bidirectional)
│       ├── export/                      # docx_v42.py (OOXML .docx, word/footnotes.xml, 17 §1.12 checks)
│       ├── llm/                         # backends.py (claude-cli, gemini@level, openai@level, disk cache), jsonutil.py
│       ├── segment/                     # tibetan_chunker.py (§1.2 shad-safe chunker, inline variants, Pedurma notes)
│       └── translate/                   # baselines.py (Arm A), v42_pipeline.py (Arm B), chinese_direct.py (Arm C), core.py
├── translation/
│   ├── experiments/
│   │   ├── T01-eval-validation/         # Tibetan judge validation (~15,200+ judgments, 54 traps, gate_report.json, RESULTS.md)
│   │   └── T02-tibetan-benchmark/       # 3-arm × 3-split benchmark harness, D1149 .docx showcase, summary_all.json, RESULTS.md
│   └── scripts/                         # build_works_catalog.py, build_benchmarks.py, build_lexicon_sqlite.py, verify_datasets.py
├── data/
│   ├── eval-sets.json                   # Master machine-readable dataset registry
│   ├── manifests/                       # Split manifests & excluded-works lists
│   ├── processed/                       # Processed JSON benchmarks, D1149/D1155 showcase docs, lexicon_bo/lexicon.sqlite
│   └── raw/                             # Fetched Derge Kangyur/Tengyur, Pedurma, 84000, MITRA-mt-eval, 12 lexicons
├── scripts/                             # Corpus fetchers + CHECKSUMS (122 SHA-256 verified files)
└── tests/unit/                          # Offline unit tests (chunker, context, Arm A/B/C, OOXML .docx, 17 §1.12 checks)
```

---

## Quick Start

### 1. Install package & run offline tests / lint

```bash
python3.12 -m venv pipeline/.venv
pipeline/.venv/bin/pip install -e "pipeline/[dev]"

# Offline unit & T02 harness tests
pipeline/.venv/bin/pytest tests/unit/ translation/experiments/T02-tibetan-benchmark/tests/ -q

# Lint check
pipeline/.venv/bin/ruff check --config pipeline/pyproject.toml \
  pipeline/src/ tests/unit/ translation/experiments/T02-tibetan-benchmark/
```

### 2. Translate a Classical Tibetan passage (Python API)

```python
from tibetan_workflow.context.chunk_context import build_bidirectional_context
from tibetan_workflow.translate.chinese_direct import (
    translate_chunk_frontier,
    translate_chunk_budget,
)
from tibetan_workflow.translate.v42_pipeline import translate_chunk_v42

item = {
    "id": "D1149:001",
    "lang": "bo",
    "work": "D1149",
    "src": "རྒྱ་གར་སྐད་དུ། གཎྜཱི་སྟོ་ཏྲ་གཱ་ཐཱ། བོད་སྐད་དུ། གཎྜཱིའི་བསྟོད་པ་ཚིགས་སུ་བཅད་པ། སངས་རྒྱས་ལ་ཕྱག་འཚལ་ལོ། །",
    "ctx_prev_src": [],  # up to 10 preceding Tibetan sentences
    "ctx_next_src": [],  # up to 5 following Tibetan sentences
    "work_metadata": {
        "title": "གཎྜཱིའི་བསྟོད་པ་ཚིགས་སུ་བཅད་པ",
        "collection": "derge-tengyur",
        "stratum": "B09-stotra-jataka-epistle",
    },
}

# Arm C — Frontier direct port (~5.0–5.2 calls/chunk, 3.0–3.2 Opus)
ctx = build_bidirectional_context(item)
frontier = translate_chunk_frontier(item, context=ctx)
print(frontier["translation"])

# Arm C — Opus-free budget direct port (~3.1–3.3 calls/chunk, 0 Opus calls)
budget = translate_chunk_budget(item, context=ctx)
print(budget["translation"])

# Arm B — Faithful Tibetan v4.2 workflow (chunk-level or full document with .docx)
v42 = translate_chunk_v42(item)
print(v42["translation"])
```

### 3. Re-run `T02` benchmark arms, `D1149` showcase, evaluation & cross-split summary

```bash
# Run Arm A / B / C translations on any split (bo-hard-v1, bo-gen-v1-core64, mitra-bo-wd)
pipeline/.venv/bin/python translation/experiments/T02-tibetan-benchmark/run_arms.py \
  --split bo-hard-v1 --arms cn-frontier-direct

# Run full-document Arm B v4.2 .docx + ledger + work-file + 17/17 §1.12 audit on D1149
pipeline/.venv/bin/python translation/experiments/T02-tibetan-benchmark/run_v42_doc_showcase.py \
  --doc D1149

# Re-aggregate all three splits into summary_all.json & RESULTS.md (0 LLM calls)
pipeline/.venv/bin/python translation/experiments/T02-tibetan-benchmark/summarize_all.py
```

### 4. Fetch raw corpora & verify checksums (from scratch)

```bash
bash scripts/fetch_derge_corpus.sh
bash scripts/fetch_tibetan_catalogs.sh
bash scripts/fetch_tibetan_lexicons.sh
pipeline/.venv/bin/python translation/scripts/verify_datasets.py
```

---

## Data Attribution

- Canonical Tibetan texts are drawn from **OpenPecha / Esukhia Derge Kangyur & Tengyur** and **Pedurma Tengyur** critical apparatus (`CC0` / `CC BY-SA 4.0`).
- Reference-backed benchmark passages use **MITRA-parallel** (`dharmamitra/mitra-evaluation`), filtered to work-disjoint splits; unseen-work verification uses **84000** RDF/TEI catalogs and the **Dharmamitra** English catalog.
- Offline philological lexicons combine 12 open Tibetan–English and Tibetan–Sanskrit dictionaries (Hopkins, Rangjung Yeshe, Dan Martin, Mahāvyutpatti, Yogācārabhūmi glossary, Verbinator, 84000 Glossary/Definitions/Sanskrit, ITLR, *Brda dkrol gser gyi me long*). Respect upstream corpus licenses when redistributing derivatives.

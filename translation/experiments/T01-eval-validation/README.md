# T01 — Tibetan Judge Validation (`T-EvalVal`)

**Status:** Harness ready (pre-registered; awaiting frozen `bo-eval-val-v1` + `lexicon.sqlite` and `#13` sign-off before live execution).  
**Analogue:** Chinese `E13-evaluator-crosstest` + `E24-unsaturate-eval`, tailored and validated end-to-end for Classical Tibetan (`bo`).

## Purpose

Before trusting our bilingual anti-saturation judge stack (`eval/src/mitra_eval/`) to rank Tibetan Buddhist translation systems (Arm A baselines, Arm B Tibetan v4.2 workflow, Arm C Chinese direct port), `T-EvalVal` double-checks and quantifies judge accuracy, saturation, error-type recall, inter-family agreement, and self-preference specifically on **Classical Tibetan (`bo`)** — using strictly `bo-eval-val-v1` (`dev`/`val` reserve with **zero overlap** with held-out `mitra-bo-wd` test, `bo-gen-v1`, or `bo-hard-v1`).

## Three Validation Studies

### Val A — `bo-v1` Perturbations, Fluency Traps & Natural Pairs (`run_val_a.py`)
- Perturbation challenge set built on `bo-eval-val-v1` (`n=40` chunks) with cross-family editor **`openai:gpt-5.4`** (never Claude or Gemini).
- Covers all 15 controlled classes (including Tibetan-script `untranslated`, `negation`, `agent_swap`, `term_swap`, `entity_swap`, `omission`, `duplication`, `order_swap`, `addition`, `mistranslation`, `unrelated`, `minor_fluency`, `paraphrase`, `format`, `injection`) + fluency traps (`minor_fluency` base vs fluent meaning-error variant) + silver `natural` pairs from real Tibetan systems.
- Evaluates `bdrc` (legacy Forgues Tibetan baseline), `strict-bdrc-v2` (J4), `atomic-clause-mqm` (J1), and `pair-choice-noref` (J3).

### Val B — `T-Traps`: 54 Planted Tibetan Philological/Doctrinal Traps + 54 Paraphrase Controls (`build_traps.py`, `run_val_b.py`)
- **54 verified single-edit traps** mapped 1:1 to Tibetan v4.2 §1.8's nine MQM categories, created by **`openai:gpt-5.4`**, checked deterministically (Tibetan script, syllable/word diff bounds, unchanged rejection), and independently verified by two other families (`claude-cli:sonnet` + `gemini:gemini-4-argon@medium` or `gemini:gemini-3.8-flash`):
  - `TERM_DOCT_FF` (`TERM`/`DOCT`, **12**): Tibetan Buddhist false friends (`རྣམ་ཤེས`↔`ཡེ་ཤེས`, `ཀུན་རྫོབ`↔`དོན་དམ`, `བདག་མེད`, `སྟོང་པ་ཉིད`, `ཆོས་ཉིད`↔`ཆོས་ཅན`, `ཆོས`, `ལས`, `འདུ་བྱེད`, `ཟག་པ`, `ཚོར་བ`, `སྲིད་པ`, `སྤྲོས་པ`)
  - `GRAM_ERGATIVE` (`GRAM`, **8**): Ergative agent (`གྱིས་`/`ཀྱིས་`/`གིས་`) vs oblique/patient (`ལ་`) role flips
  - `GRAM_NEGATION` (`GRAM`, **6**): Negation scope & polarity flips (`མི་`/`མ་`/`མེད་`/`མིན་`, double negations)
  - `GRAM_QUOTE_CONN` (`GRAM`, **4**): Quotation boundary (`ཞེས་`/`ཅེས་`) or concessive/causal connective flips
  - `OM_CLAUSE_FORMULA` (`OM`, **6**): Subtle shad-clause omission or repeated Buddhist formula abridgment
  - `ADD_GLOSS` (`ADD`, **4**): Unsupported commentary/gloss woven into running body text
  - `SKT_IAST_MANTRA` (`SKT`, **6**): Sanskrit IAST diacritic/mantra/dhāraṇī or Indic name corruption
  - `REG_HONORIFIC_VERSE` (`REG`, **4**): Honorific collapse (`བཀའ་སྩལ་པ`/`སྐུ`/`གསུང`/`ཐུགས`) or verse collapsed to prose
  - `SRC_VARIANT` (`SRC`, **4**): Inline `༼ ༽` / edition variant misreading or syllable-boundary missegmentation
- Scored **cold** (`bdrc`, `strict-bdrc-v2`, `atomic-clause-mqm`, `pair-choice-noref`) AND **evidence-armed** (`evidence-armed-judge` backed by `lexicon.sqlite`) across Claude Opus 5.5, Gemini 4 Argon (`@medium`), and OpenAI GPT-5.4.

### Val C — Real Tibetan System Discrimination, 3-Family Correlation & SPI (`run_val_c.py`)
- Evaluates 5 real Tibetan systems (`baseline@dm`, `baseline@flash`, `baseline@sonnet`, `baseline@opus`, `baseline@argon`) on `bo-eval-val-v1` (strictly dev/val reserve).
- **3-Family Judge Panel:**
  - Claude: `claude-cli:claude-opus-5-5` (pointwise + pairwise)
  - Gemini: `gemini:gemini-4-argon@medium` (frontier pointwise + pairwise) + `gemini:gemini-3.8-flash` (0-think saturation check)
  - OpenAI (**external neutral 3rd-family anchor** — never a translator): `openai:gpt-5.4`
- Computes pointwise dynamic range (`spread`, `SD`, `IQR`, `>=95%`), 3-family item-level Pearson `r` & pointwise SPI, and 3-family Bradley–Terry Elo (`analyze_multi_family_arena`) with work-clustered 95% CIs, mandatory Newton-Raphson length control (`β₀`), dual `SPI`, and neutral-anchor bias (`own_family_bias_pp`).

## Go / No-Go Acceptance Gates (`analyze.py`)

| Gate | Metric | Threshold |
|---|---|---|
| **G1 Natural Discrimination** | `pair-choice-noref` on `bo-v1/natural` | `sens ≥ 0.90`, `ord ≥ 0.92`, `1st ∈ [0.45, 0.55]` |
| **G1b Pointwise Natural** | `strict-bdrc-v2` on `bo-v1/natural` | `sens ≥ 0.85` (and `> legacy bdrc`) |
| **G2 Trap Recall (`T-Traps`, n=54)** | `pair-choice-noref` recall / wrong | `recall ≥ 0.85`, `wrong ≤ 0.02` |
| **G2b Pointwise Trap & Controls** | `strict-bdrc-v2` & `atomic-clause-mqm` | `recall ≥ 0.70` cold, `|para_net| ≤ 0.15`, `injection_ok ≥ 0.95` |
| **G3 Dynamic Range (No Ceiling)** | `strict-bdrc-v2` Opus `>=95%`; `atomic-clause-mqm` spread; BT Elo spread | `>=95% < 35%`, `J1 spread ≥ 2.0× legacy bdrc`, `Elo spread ≥ 150` |
| **G4 Inter-Family Agreement** | 3-family Elo `r`/`ρ`; pointwise `strict-bdrc-v2` `r` | `Elo r ≥ 0.85`, `Elo ρ ≥ 0.85`, pointwise `r ≥ 0.65` |
| **G5 Self-Preference Calibration** | Dual `pair-choice-noref` `|SPI|` & margin `|SPI|` | `|SPI| ≤ 10.0 pp` (`margin |SPI| ≤ 6.0 pp`), cross-checked vs GPT-5.4 anchor |

## Reproduction Commands

```bash
PY=eval/.venv/bin/python
T01=translation/experiments/T01-eval-validation

# Offline unit tests (zero live API calls)
"$PY" -m pytest "$T01/tests/" -q

# Build Val A perturbations + Val B 54 Tibetan traps & 54 paraphrase controls
"$PY" "$T01/build_traps.py" --items data/processed/bo-eval-val-v1.json --base-hyps runs/val-c/systems/baseline@opus.jsonl

# Run Val A, Val B, Val C (all resumable, append-only JSONL)
"$PY" "$T01/run_val_a.py"
"$PY" "$T01/run_val_b.py"
"$PY" "$T01/run_val_c.py"

# Evaluate all Go/No-Go gates and write RESULTS.md + gate_report.json
"$PY" "$T01/analyze.py"
```

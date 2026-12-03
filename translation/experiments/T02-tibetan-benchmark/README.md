# T02 — Classical Tibetan Buddhist Translation Benchmark (Arms A vs. B vs. C)

Pre-registered, work-disjoint comparative evaluation of three Classical Tibetan → English translation paradigms, mirroring the rigor and statistical methodology of Chinese experiments E23–E24:

- **Arm A — Base Chunk-Level Baselines:**
  - `baseline@dm` (Dharmamitra production Tibetan MT via `cat-translate`)
  - `src10@flash` (`gemini:gemini-3.8-flash@high`, +10 prev Tibetan sentences)
  - `src10@argon` (`gemini:gemini-4-argon@medium`, +10 prev Tibetan sentences)
  - `src10@sonnet` (`claude-cli:sonnet`, +10 prev Tibetan sentences)
  - `src10@opus` / `M0` (`claude-cli:claude-opus-5-5`, +10 prev Tibetan sentences)
  - Plus `0shot@flash`, `0shot@argon`, `0shot@sonnet`, `0shot@opus` on `mitra-bo-wd` (exact E23 parity).
- **Arm B — Tibetan v4.2 Workflow System (`tibetan-v4.2-instructions.md`):**
  - `v42@standard`: Full faithful v4.2 pipeline (Parse+Variants → Independent Opus Draft ∥ Independent Gemini 4 Argon `@high` verbatim §3.1 prompt → MQM 9×4 Compare/Resolve/Completeness/Self-Review → Observable Light/Standard/Heavy Tiering + Isolated Fresh Reviewer on Heavy + 1-in-10 sample + Resolution → Running Term Ledger + Resumable Working File + 17 §1.12 checks).
  - `v42@with-dm`: Optional ablation enabling v4.2's `DHARMAMITRA: yes` 3rd witness on `bo-hard-v1`.
  - Pure running English (`translation`, with `⟦?⟧` and footnote anchors cleanly separated) is judged blind apples-to-apples against Arms A and C.
- **Arm C — Direct Application of the Chinese E23 System to Tibetan:**
  - `cn-frontier-direct`: Direct port of `E23-v2-RevF` (~5.1 calls/chunk: bidirectional `prev10`+`next5` + `<work_metadata>`, conditional sparse-punctuation `C1` pre-parse, 3-way `[Opus, Argon@medium, Flash@high]` drafts, Opus anti-bloat guided fusion, conservative Opus source-audit + Tibetan syllable/lint guard).
  - `cn-budget-direct`: Direct port of `E23-Argon-Guard` (~3.3 calls/chunk, strictly **0 Opus calls** enforced at runtime).

## Frozen Work-Disjoint Splits (Zero Overlap)
1. `mitra-bo-wd` (`n=64` test = 16×4 collections, reference-backed)
2. `bo-gen-v1` (`n=96` unseen canonical works = 8×12; `core64` stratified flag `8×8`)
3. `bo-hard-v1` (`n=60` unseen hard works = 6×10: `H1-archaic-imperial`, `H2-scholastic-debate`, `H3-variants-apparatus`, `H4-esoteric-tantra`, `H5-verse-gatha`, `H6-root-commentary`)
4. `v42_doc_showcase` (`D1149` 16 chunks & `D1155` 21 chunks with Pedurma `Durchen` apparatus — end-to-end Arm B `.docx` deliverable showcase)

## 3-Family Multi-Judge Panel
- Claude: `claude-cli:claude-opus-5-5`
- Gemini: `gemini:gemini-4-argon@medium`
- Neutral External Anchor (zero translator overlap): `openai:gpt-5.4`

## Usage
```bash
# 1. Generate translations (resumable atomic JSONL)
pipeline/.venv/bin/python translation/experiments/T02-tibetan-benchmark/run_arms.py \
  --split bo-hard-v1 --arms baseline@dm src10@argon src10@opus v42@standard cn-frontier-direct cn-budget-direct --workers 4

# 2. Run multi-family evaluation (pointwise + 3-family pairwise BT Elo)
eval/.venv/bin/python translation/experiments/T02-tibetan-benchmark/run_eval.py \
  --split bo-hard-v1 --arms baseline@dm src10@argon src10@opus v42@standard cn-frontier-direct cn-budget-direct \
  --pointwise strict-bdrc-v2 atomic-clause-mqm evidence-armed-judge bdrc \
  --judges opus argon gpt54 --pairwise-preset primary --workers 4

# 3. Aggregate results, 3-family BT Elo, length-controlled beta0, CIs & Pareto tables
eval/.venv/bin/python translation/experiments/T02-tibetan-benchmark/analyze.py \
  --split bo-hard-v1

# 4. Run full-document Arm B v4.2 .docx showcase
pipeline/.venv/bin/python translation/experiments/T02-tibetan-benchmark/run_v42_doc_showcase.py \
  --doc D1149
```

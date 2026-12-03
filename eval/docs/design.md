# Evaluator design: Sebastian's recipe

Written 2026-11-10, before any code. It records what we read, what we copied, and where we deliberately diverge.

## What Sebastian asked for (email, 2026-11-05)

1. LLM-as-a-judge; Gemini 3.8 Flash is "the best performing model for now".
2. **Absolute mode:** give the judge input sentence + reference + MT prediction, ask for a score 1–100.
3. **Comparison mode (preferred when comparing systems):** pairwise inputs. The judge gives each of the two translations a 1–100 score, then **Elo** over many models' outputs.
4. **No reasoning budget** on the judge (cost up, quality flat).
5. **MQM annotation** on request, shipped along with the score, for qualitative diagnosis on a few examples.

## What his own setup actually does (read 2026-11-10)

Source: the public Dharmamitra leaderboard (`github.com/dharmamitra/dharmamitra-leaderboard`: `README.md`, `build_leaderboard.py`, `arena_elo.json`, the methodology notes in `index.html`).
- **Arena.** All pairs of the systems, each judged on the **same 100 items**. The page prose says 50 systems, 1,225 pairs and 122,500 verdicts; `arena_elo.json` at the same commit has 52 systems and the commit message says 132,600 verdicts (see `docs/research/sebastian.md`). Judge: **gemini-3.1-flash-lite**, shown **source + human reference + both translations**.
- **Order.** Presentation order is **randomized per comparison**, one order per comparison. He measured a **first-position win rate of 54.5 %**, which randomization spreads evenly but does not remove.
- **Rating.** **Bradley–Terry maximum likelihood** ("the order-independent form of Elo"), on the Elo scale with the field mean at 1500. A 100-point gap ≈ 64 % win probability.
- **Confidence intervals.** 95 % CIs come from **resampling items**, which is the unit that actually varies.
- **Item selection.** Items are "chosen to discriminate". Formulaic sentences where every system produces the same output are dropped, as are items whose reference repeats elsewhere in the test set, and the rest are balanced across language pairs.
- **Separate tables.** Retrieval-augmented runs and high-thinking-budget runs are listed apart from closed-book runs but rated on the same scale.
- **Stated caveat.** The judge is Gemini and most top systems are Gemini, so same-family preference cannot be ruled out.
- **Code not public.** The arena code (`mitra-evaluation/run_arena_tournament.py`, `fit_elo.py`) is not in the public `mitra-evaluation` repo, and neither is the judge prompt. We reimplement from the description above.

The WMT 2026 MITRA-MT paper (Nehrdich & Keutzer, 2026.wmt-main.26, §5.2) used a **reference-based GEMBA-style** prompt (Kocmi & Federmann 2023) with two cross-family judges, Gemini 3.1 Flash-Lite and Claude Sonnet 5. The two judges agreed at system level, ρ = 0.99. The paper does not print the prompt either.

## What we already know locally (chinese-workflow, E12/R14, 2026-11-05)

- **Gemini 3.8 Flash failed several perturbation checks** in E12's meta-eval:
  - bo: order swap 0.62, omission 0.79
  - zh: entity swap 0.73, order swap 0.75, term swap 0.83
  - It rewards paraphrase on zh (+3.75 over the reference), and its zh scores bunch at the ceiling (94.6–97.4).
- **Opus 5.5 passed every class.**
- **Hence two judges** (the user's decision, 2026-11-10): Flash per Sebastian, plus Opus as a cross-family check. We report agreement between them.
- **Position bias, self-preference, length bias and context** effects are all documented (R14 F2–F6, F18–F19). BDRC found that judges under-score context-dependent passages when they see each one alone, so the preceding source context is passed when available.

## Design

| Piece | Choice | Why |
|---|---|---|
| Absolute prompt | GEMBA-DA, reference-based, rescaled to 1–100, JSON out | What Sebastian and the WMT paper describe |
| Reference framing | "one acceptable published translation; judge meaning against the source; don't penalise valid alternatives" | MITRA references are Bertalign-aligned and sometimes free (R14 F7, F11) |
| MQM | optional `--mqm` flag. GEMBA-MQM categories and severities, errors listed *before* the score, penalty 25/5/1 computed by us | Sebastian's "ship it along". AutoMQM finds errors-first is better. It uses a separate prompt hash, so MQM and plain scores are never mixed |
| Pairwise prompt | source + reference + "Translation 1/2"; a 1–100 score for each; equal scores allowed | Sebastian's arena |
| Order | `--orders random` (one order per comparison, as in his arena) or `both` (default; each order is its own game) | `both` cancels position bias exactly at 2× cost. Our runs are small enough to afford it |
| Verdict | higher score wins, equal = tie (½ win each) | |
| Rating | Bradley–Terry MLE by the MM algorithm, a weak prior (one virtual win and one virtual loss against a 1500 anchor) so undefeated systems stay finite, Elo scale centred at a field mean of 1500 | Bradley–Terry MLE and the 1500 mean are his. The solver and the prior are ours (his are not public) |
| CIs | 95 % percentile bootstrap over items (200 resamples), refitting each time | Item resampling at 95 % is his. The resample count and interval type are ours (his are not public) |
| Item selection | per item: mean pairwise character-level distance (100 − chrF) between system outputs. Drop duplicate references and items where any system is missing. Take the top N, balanced by language | Same idea as his "discriminative" items. chrF keeps it free (no LLM calls) |
| Blinding | system names never reach the judge. Candidates are whitespace-normalised only | R14 F2 |
| Injection guard | the prompt says candidate text is data | R14 / E12 meta-eval found a +22-point exploit without it |
| Reasoning | Gemini API: `thinkingBudget: 0`. agy has no zero tier, so its lowest tier is `-low`. Claude CLI: `--effort low` | Sebastian: no reasoning budget |
| Judges | `agy:gemini-3.8-flash-low` (or `gemini:<id>` once a key exists) and `claude-cli:claude-opus-5-5` | User decision |
| Agreement report | system-level Spearman of Elo; per-comparison verdict agreement; first-position win rate per judge | Tells us whether to trust Flash alone |

Built since (2026-11-11):
- the perturbation meta-evaluation, as `meval bench` ([benchmark.md](benchmark.md));
- one interface over all judge methods, and improvement candidates tested on it (`methods.py`, `variants.py`);
- the programmatic `Evaluator`, GEPA and DSPy adapters and harness helpers ([integration.md](integration.md)).

Not built yet:
- human calibration (the plan is at the end of benchmark.md)
- per-collection tables

## Data contract

- `items.jsonl`: `{id, lang, src, ref, ctx?, group?}` (strings).
- `systems/<name>.jsonl`: `{id, hyp}`.
- Importers:
  - E12 chunk runs, through `data/processed/e12/<lang>.json` and `runs/<arm>/<lang>-<split>.jsonl`.
  - MITRA-zh-eval `zh2en_with_ids.tsv` (items only; systems must be translated separately).

## Re-check against sources (2026-11-10)

`docs/research/sebastian.md` re-checked every row above. Nothing in `src/mitra_eval` contradicts a public source. The code is unchanged; four bugs found by the new tests are fixed in `docs/mitra_eval-bugfixes.patch`, not yet applied. Known gaps between our arena and his:

- **Ties.** We allow equal scores (tie = half a win). His published `arena_elo.json` shows no half-wins, so his arena looks like a forced choice. The public page says the judge is asked which translation is better; the two 1–100 scores come from his email only.
- **First-position rate.** Ours is over decided games; his 54.5 % is over all comparisons.
- **Duplicate references.** `meval select` only matches his rule if the whole test set is in the run directory.
- **Claude CLI judge and reasoning.** Probed 2026-11-10: `claude-cli:claude-opus-5-5` emits a thinking block on judge prompts at `--effort low`, and also with `MAX_THINKING_TOKENS=0` or `alwaysThinkingEnabled: false`. It therefore does not meet "no reasoning budget". `agy:gemini-3.8-flash-low` reported zero thinking tokens. `agy:claude-opus-5-5-low` runs the same model with zero thinking tokens (all 48 smoke calls), so it replaces `claude-cli:` as the cross-family judge; its quota is small.

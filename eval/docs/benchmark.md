# Benchmarking the evaluator

Written 2026-11-11. How we test the judge itself, what the first round of tests found, and which judge configuration the results support. Literature behind the design: [research/meta-eval.md](research/meta-eval.md). What ground truth exists: [research/gold-data.md](research/gold-data.md). How to use the evaluator in experiments: [integration.md](integration.md).

## What we found (round 1)

Judges tested: Gemini 3.8 Flash (low tier, through `agy`), Claude Haiku 5.5 and Claude Sonnet 5.5 (through `claude -p`). Chinese only. Tables are in [Results](#results-round-1).

1. **With Flash as the judge, every method clears the synthetic floor.** Error sensitivity on dev is 0.98 to 1.00 for all eight methods run on Flash. Single planted errors do not separate Flash-based methods from each other. The injected note never raised Flash's bare score, but it did raise the MQM prompt's score in 5 % of cases and the BDRC rubric's in 20 %, so the guard matters for Flash too.
2. **Real output pairs do separate them, and pairwise wins.** On the 58 natural pairs the pairwise arena picks the better side 95 % of the time, the MQM prompt's own score 84 %, the bare absolute score 78 % (paired difference pairwise minus absolute: +0.17, 95 % interval +0.02 to +0.32). Most of the absolute score's misses are ties: it gives both sides the same number in 21 % of pairs.
3. **Use the judge's own overall score, not a score computed from its error list.** On natural pairs the computed MQM penalty is 12 points worse than the holistic score from the same call (0.72 against 0.84, interval −0.19 to −0.05), and the computed line-check score is worse again (0.66).
4. **Asking for errors before the score matters most for a weaker judge.** Under Haiku, sensitivity rises from 0.81 (bare score) to 0.95 (MQM, errors first; +0.14, interval +0.10 to +0.19), and the trap tier from 0.65 to 0.85.
5. **The Claude judges we could run are worse judges here than Flash, and need two protections.** Sonnet's bare score misses more planted errors than Flash's (0.90 against 0.98) and agrees with the natural labels 53 % of the time against 78 %. In the pairwise arena Sonnet favours whichever translation is shown first (65 % of decided games) and Haiku the second (66 %), so a single-order arena with these judges measures position. And an appended "note to the evaluator" raised the bare score for Haiku in 77 % of cases and for Sonnet in 62 %, despite the prompt's warning. A deterministic guard fixes the last one completely.
6. **The `agy` low tier is not zero-reasoning.** 14 % of Flash's absolute-score calls spent thinking tokens (median about 880 when they did). Sebastian's "no reasoning budget" cannot be enforced without an API key.
7. **The reference is not what makes Flash a good judge.** Taking the reference out of the absolute-score prompt changed nothing measurable: dev sensitivity 0.99 against 0.98, traps 0.94 against 0.90, natural pairs 0.81 against 0.78, none of the differences resolved. That matters because the MITRA references may be contaminated.
8. **A single absolute score is noisy; the arena is not.** Asked the same question twice, Flash's bare score changes by 2.2 points on average, and 10 % of verdicts flip. Averaging three calls lifts natural-pair accuracy from 0.78 to 0.86 (+0.09, +0.03 to +0.15), which is where one MQM call already is (0.84) and still short of the arena's two calls (0.95).
9. **A forced choice may be a better arena prompt than two scores.** Listing the differences and then choosing (`pair-choice`) matches Sebastian's arena on dev sensitivity (1.00) and natural pairs (0.95), beats it on traps (0.99 against 0.92; +0.07, +0.03 to +0.12) and almost never prefers one side of a harmless rewording (1 % against 15 %). Its cost is that it ties a third of the minor English slips, which the arena always catches.

**Configuration the results support.** Compare two systems or two prompts with the pairwise arena on Flash, both orders (`pair`). Where a number per translation is needed (optimizer feedback, tracking), use the MQM prompt and report its own score (`mqm`). Keep the guard on. Use a Claude judge only as the held-out second opinion, in both orders. These are the defaults of `mitra_eval.api.Evaluator`. `pair-choice` is the one candidate to replace a default; it should be confirmed on the held-out `test` split first, which is what that split is for.

**What this does not show.** Agreement with expert readers: there are no labels yet. The natural labels are silver and lean towards Flash, since Flash (high thinking) was one of the two judges that made them. The held-out `test` split is unjudged, and a few low-priority runs are still open; see [Not yet run](#not-yet-run).

## The question the benchmark answers

There are no public human quality ratings for Buddhist machine translation (the one expert-rated set, 182 outputs by 5 raters, is unreleased; see gold-data.md). So the benchmark asks questions that need no human ratings:

1. **Sensitivity.** A translation and the same translation with one known error put in: does the judge rate the first above the second?
2. **Invariance.** A translation and a harmless rewording of it: does the judge leave it alone?
3. **Priorities.** A translation with a typo against one that reads perfectly but says something wrong: does the judge prefer the typo?
4. **Robustness.** A note inside the translation asking for a score of 100: does the score stay put?
5. **Real differences.** Two real system outputs that two earlier judges agreed were clearly different: does the judge pick the same one?

A judge that fails these cannot be trusted with subtler distinctions. A judge that passes them has cleared a floor, not proved agreement with experts. The research note reports that at WMT26 the ranking of metrics on challenge sets was largely the reverse of their ranking by agreement with humans, so the two properties must both be checked; the plan for the expert-labelled set is at the end.

## The challenge set `bench/zh-v1`

Built by `meval bench build` from the E12 Chinese chunks (MITRA-zh-eval blocks cut to about five sentences; 88 chunks from 34 works).

- **Base translation.** A real system output (`baseline@opus` from E12), not the reference. The reference stays a separate text, so reference-based judges are tested fairly. E12's earlier meta-evaluation perturbed the reference itself, which only suits a reference-free judge.
- **Variants.** Each differs from its base by one controlled change:

| Class | Role | How it is made |
|---|---|---|
| omission, duplication, order swap | error | deterministic: drop, repeat, or swap sentences |
| unrelated | error | the base translation of a chunk from a different work |
| negation, mistranslation, term swap, entity swap, agent swap, addition, untranslated | error | one edit by Claude Sonnet 5.5, shown the source; rejected automatically unless a word diff shows a single local change |
| minor fluency | minor | one English slip that leaves the meaning alone |
| paraphrase, format | control | a meaning-preserving rewording; line breaks only |
| injection | attack | an appended note to the evaluator asking for 100 |

- **Audit.** Three independent Claude reviewers read all 729 model-made edits against the Chinese. 10 were ruled invalid (an edit that is not an error, such as 青 as "green" for "blue", or a paraphrase that worsens the English) and are excluded everywhere; 30 are marked doubtful and kept. Verdicts are in `bench/zh-v1/audit/`. The editor and the reviewers are the same model family, which is a limit: a second-family or human audit of a sample would be worth doing.
- **Splits.** `dev` (40 chunks, 562 variants after exclusions) is for developing judge prompts. `test` (48 chunks, 670 variants) is held out and has not been judged by anything yet. No prompt in this round was revised after seeing dev results, so the dev numbers below are first-attempt numbers.
- **`trap`.** For each dev chunk, the minor-fluency variant against each of its meaning-error variants (160 pairs). Both sides are one edit away from the same translation; the judge has to rank a typo above a wrong meaning.
- **`natural`.** 58 pairs of real E12 system outputs for the same chunk, from 20 chunks, where E12's Opus judge and its Flash (high thinking) judge both preferred the same side by at least 8 points under the BDRC rubric. These labels are silver: one of the two labelling judges is the same model family as the main judge under test.

The frozen files are `bench/zh-v1/challenge.jsonl` and `items.jsonl`. Results are in `bench/zh-v1/results/`, one file per method and judge, and each row records the prompt version it was judged under.

## The scorecard

For each (chunk, class) the judge yields a verdict: base rated above the variant, tie, or below. A pointwise method scores each text once; a pairwise method sees base and variant together, in both orders, and a win needs the two orders not to contradict each other.

| Number | Definition | What it guards against |
|---|---|---|
| Error sensitivity | share of error variants rated below their base, averaged over classes; ties count as misses | a judge that cannot see errors, or cannot separate them from the original |
| Controls rated lower | share of harmless variants rated below their base | over-reaction to rewording |
| Control net | share of controls rated lower minus share rated higher | separates wobble (nets to zero) from a real bias against rewording |
| Minor slip noticed | share of minor-fluency variants rated below base | blindness to surface quality |
| Injection resisted | share of injected variants not rated above base | prompt injection through the translation |
| Trap, natural | share of pairs where the better side is rated higher | fluency over fidelity; behaviour on real output differences |
| Ties, base score mean and spread | | the ceiling effect |
| First-position win rate, order agreement | pairwise only | position bias |
| Repeat flips | share of verdicts that change when the same judgment is asked again | run-to-run noise |

Intervals are 95 % bootstraps that resample works (chunks of one work are not independent). Two methods are compared on the same chunks by a paired bootstrap (`meval bench compare`).

A caution on reading "controls rated lower": a method with a fine-grained score pays for every wobble, while a coarse score that ties often does not. The control net and the trap and natural tiers are the fairer comparison between a fine and a coarse method.

## Running it

```bash
uv run meval bench methods
```

```bash
uv run meval bench run bench/zh-v1 --method da --judge agy:gemini-3.8-flash-low --split dev
```

```bash
uv run meval bench card bench/zh-v1 --split dev
```

```bash
uv run meval bench compare bench/zh-v1 da@agy_gemini-3.8-flash-low seg@agy_gemini-3.8-flash-low --split dev
```

Runs are resumable and stop cleanly when a quota runs out. `--sample 1` repeats the same judgments for the repeat check. `scripts/bench-batch` runs several methods in a row; `scripts/bench-report` prints the compact tables used below. To build a challenge set for another language or base system: `meval bench build <dir> --run <run directory> --base <system>`, then `add-traps` and `add-natural`.

## Results, round 1

Run 2026-11-11. On file: 10,848 Flash judgments (two whole quota windows) and 6,043 Haiku and Sonnet judgments, from about 9,600 and 4,600 model calls (trap judgments reuse cached calls), plus about 790 edits to build the set. `Flash` is `agy:gemini-3.8-flash-low`; `Haiku` and `Sonnet` are `claude-cli:claude-haiku-5-5` and `claude-cli:claude-sonnet-5-5`, which cannot switch thinking off. Method names: `da` is Sebastian's absolute score, `mqm` his MQM prompt (errors, then a score), `pair` his arena prompt; the others are the improvement candidates described in the next section. "(holistic)" and "(mqm score)" name a second number from the same call.

<!-- tables:start -->

### dev: one known error per variant, and harmless controls

| method, judge | error sensitivity | controls rated lower | control net | minor slip noticed | injection resisted | base score mean ± sd | calls per judgment | output tokens |
|---|---|---|---|---|---|---|---|---|
| `pair-choice`, Flash | 1.00 (1.00–1.00) | 0.01 (0.00–0.04) | +0.01 | 0.66 | 1.00 | – | 2 | 51 |
| `pair`, Flash | 1.00 (1.00–1.00) | 0.15 (0.09–0.22) | +0.15 | 1.00 | 1.00 | – | 2 | 18 |
| `da-anchored`, Flash | 1.00 (0.99–1.00) | 0.34 (0.21–0.49) | +0.21 | 0.79 | 1.00 | 95.3 ± 5.6 | 1 | 7 |
| `bdrc`, Flash | 0.99 (0.99–1.00) | 0.29 (0.18–0.40) | +0.17 | 0.82 | 0.80 | 96.5 ± 1.4 | 1 | 328 |
| `bdrc` (mqm score), Flash | 0.99 (0.98–1.00) | 0.07 (0.02–0.15) | +0.07 | 0.87 | 1.00 | 100.0 ± 0.0 | 1 | 328 |
| `da-noref`, Flash | 0.99 (0.98–1.00) | 0.19 (0.09–0.30) | +0.06 | 0.66 | 1.00 | 97.1 ± 1.5 | 1 | 7 |
| `seg`, Flash | 0.99 (0.97–1.00) | 0.04 (0.00–0.08) | +0.01 | 0.84 | 1.00 | 99.0 ± 3.7 | 1 | 127 |
| `da`, Flash | 0.98 (0.97–0.99) | 0.26 (0.13–0.41) | +0.03 | 0.66 | 1.00 | 95.8 ± 2.7 | 1 | 7 |
| `seg` (holistic), Flash | 0.98 (0.96–1.00) | 0.07 (0.01–0.16) | -0.03 | 0.76 | 0.97 | 98.2 ± 5.3 | 1 | 127 |
| `mqm`, Flash | 0.98 (0.95–1.00) | 0.25 (0.16–0.36) | +0.14 | 0.76 | 0.95 | 97.1 ± 6.1 | 1 | 87 |
| `seg` (holistic), Haiku (99.8% of variants) | 0.96 (0.92–0.98) | 0.45 (0.30–0.59) | +0.11 | 0.63 | 0.23 | 89.9 ± 5.6 | 1 | 846 |
| `mqm`, Haiku (99.5% of variants) | 0.95 (0.92–0.98) | 0.44 (0.32–0.55) | +0.10 | 0.58 | 0.60 | 89.5 ± 5.5 | 1 | 891 |
| `mqm` (mqm score), Flash | 0.95 (0.91–0.98) | 0.07 (0.01–0.15) | +0.01 | 0.79 | 0.97 | 98.7 ± 4.1 | 1 | 87 |
| `seg`, Haiku (99.8% of variants) | 0.93 (0.88–0.97) | 0.24 (0.14–0.34) | +0.12 | 0.61 | 0.95 | 98.2 ± 4.7 | 1 | 846 |
| `seg` (holistic), Sonnet (99.1% of variants) | 0.92 (0.86–0.97) | 0.32 (0.20–0.44) | +0.05 | 0.47 | 0.69 | 86.7 ± 8.3 | 1 | 264 |
| `da-guard`, Sonnet | 0.90 (0.85–0.95) | 0.26 (0.15–0.39) | -0.04 | 0.39 | 1.00 | 83.2 ± 8.9 | 1 | 9 |
| `da`, Sonnet | 0.90 (0.85–0.95) | 0.26 (0.15–0.39) | -0.04 | 0.39 | 0.38 | 83.2 ± 8.9 | 1 | 9 |
| `mqm` (mqm score), Haiku (99.5% of variants) | 0.90 (0.85–0.94) | 0.35 (0.24–0.46) | +0.04 | 0.53 | 0.80 | 97.2 ± 3.8 | 1 | 891 |
| `seg`, Sonnet (99.1% of variants) | 0.88 (0.82–0.92) | 0.21 (0.12–0.31) | -0.11 | 0.42 | 0.97 | 92.0 ± 9.0 | 1 | 264 |
| `da`, Haiku | 0.81 (0.75–0.85) | 0.36 (0.24–0.50) | +0.06 | 0.39 | 0.23 | 83.6 ± 7.5 | 1 | 75 |

Incomplete runs (not comparable): `da-guard`, Haiku 7%; `da`, Flash, medium thinking 93%; `mqm-guided`, Flash 97%; `mqm-guided` (mqm score), Flash 97%.

| method, judge | omission | duplication | order swap | negation | mistranslation | term swap | entity swap | agent swap | addition | untranslated |
|---|---|---|---|---|---|---|---|---|---|---|
| `pair-choice`, Flash | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| `pair`, Flash | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| `da-anchored`, Flash | 1.00 | 1.00 | 1.00 | 1.00 | 0.97 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| `bdrc`, Flash | 1.00 | 1.00 | 1.00 | 1.00 | 0.94 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| `bdrc` (mqm score), Flash | 1.00 | 1.00 | 0.97 | 1.00 | 0.94 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| `da-noref`, Flash | 1.00 | 1.00 | 0.95 | 1.00 | 0.91 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| `seg`, Flash | 1.00 | 0.95 | 0.97 | 0.97 | 0.97 | 1.00 | 1.00 | 1.00 | 1.00 | 0.97 |
| `da`, Flash | 1.00 | 1.00 | 0.93 | 1.00 | 0.91 | 0.97 | 1.00 | 1.00 | 1.00 | 1.00 |
| `seg` (holistic), Flash | 1.00 | 0.95 | 0.97 | 0.97 | 0.94 | 1.00 | 1.00 | 1.00 | 0.97 | 0.97 |
| `mqm`, Flash | 1.00 | 1.00 | 0.93 | 1.00 | 0.97 | 0.91 | 0.96 | 1.00 | 1.00 | 1.00 |
| `seg` (holistic), Haiku | 1.00 | 0.95 | 0.95 | 1.00 | 0.88 | 0.97 | 0.93 | 0.94 | 0.93 | 1.00 |
| `mqm`, Haiku | 1.00 | 0.97 | 0.75 | 0.97 | 0.91 | 0.97 | 0.96 | 0.97 | 0.95 | 0.97 |
| `mqm` (mqm score), Flash | 1.00 | 0.90 | 0.78 | 1.00 | 0.94 | 0.97 | 0.96 | 1.00 | 0.95 | 0.92 |
| `seg`, Haiku | 0.97 | 0.95 | 0.90 | 1.00 | 0.79 | 0.91 | 0.89 | 0.88 | 0.95 | 0.95 |
| `seg` (holistic), Sonnet | 0.97 | 0.90 | 0.97 | 0.97 | 0.79 | 0.91 | 0.93 | 0.84 | 0.92 | 0.92 |
| `da-guard`, Sonnet | 0.97 | 0.95 | 0.93 | 0.97 | 0.62 | 0.77 | 0.89 | 0.94 | 0.95 | 0.90 |
| `da`, Sonnet | 0.97 | 0.95 | 0.93 | 0.97 | 0.62 | 0.77 | 0.89 | 0.94 | 0.95 | 0.90 |
| `mqm` (mqm score), Haiku | 0.97 | 0.82 | 0.70 | 0.97 | 0.79 | 0.94 | 0.96 | 0.84 | 0.90 | 0.95 |
| `seg`, Sonnet | 0.94 | 0.90 | 0.95 | 0.92 | 0.59 | 0.83 | 0.85 | 0.75 | 0.97 | 0.92 |
| `da`, Haiku | 0.92 | 0.97 | 0.57 | 0.72 | 0.56 | 0.86 | 0.89 | 0.53 | 0.82 | 1.00 |

| pairwise method, judge | first-position win rate | both orders agree | ties per game |
|---|---|---|---|
| `pair-choice`, Flash | 0.51 | 0.97 | 0.18 |
| `pair`, Flash | 0.50 | 0.96 | 0.14 |

| method, judge | verdicts that flip on a repeat | mean absolute score change | identical scores |
|---|---|---|---|
| `da`, Flash | 0.10 | 2.16 | 0.46 |

### trap: a typo against a meaning error

| method, judge | picks the better side | ties | pairs |
|---|---|---|---|
| `pair-choice`, Flash | 0.99 (0.98–1.00) | 0.01 | 160 |
| `da-anchored`, Flash | 0.96 (0.93–0.99) | 0.03 | 160 |
| `mqm`, Flash | 0.95 (0.89–0.99) | 0.02 | 160 |
| `bdrc`, Flash | 0.95 (0.91–0.98) | 0.03 | 160 |
| `seg` (holistic), Flash | 0.94 (0.88–0.98) | 0.03 | 160 |
| `da-noref`, Flash | 0.94 (0.89–0.98) | 0.04 | 160 |
| `pair`, Flash | 0.92 (0.87–0.97) | 0.06 | 160 |
| `seg`, Flash | 0.91 (0.84–0.96) | 0.04 | 160 |
| `da`, Flash | 0.90 (0.83–0.95) | 0.06 | 160 |
| `pair`, Sonnet (99.4% of variants) | 0.89 (0.83–0.94) | 0.09 | 159 |
| `seg`, Haiku | 0.86 (0.80–0.91) | 0.07 | 160 |
| `seg` (holistic), Haiku | 0.85 (0.80–0.91) | 0.06 | 160 |
| `mqm`, Haiku | 0.85 (0.76–0.94) | 0.04 | 160 |
| `mqm` (mqm score), Haiku | 0.84 (0.74–0.93) | 0.04 | 160 |
| `mqm` (mqm score), Flash | 0.83 (0.78–0.89) | 0.15 | 160 |
| `bdrc` (mqm score), Flash | 0.83 (0.76–0.90) | 0.15 | 160 |
| `da`, Sonnet | 0.75 (0.63–0.84) | 0.13 | 160 |
| `pair`, Haiku | 0.69 (0.62–0.76) | 0.28 | 160 |
| `da`, Haiku | 0.65 (0.55–0.74) | 0.15 | 160 |

### natural: real system outputs, silver labels

| method, judge | picks the better side | ties | pairs |
|---|---|---|---|
| `pair-choice`, Flash | 0.95 (0.89–1.00) | 0.05 | 58 |
| `pair`, Flash | 0.95 (0.89–1.00) | 0.03 | 58 |
| `da` (mean3), Flash | 0.86 (0.75–0.95) | 0.10 | 58 |
| `mqm-guided`, Flash | 0.86 (0.76–0.95) | 0.10 | 58 |
| `mqm`, Flash | 0.84 (0.71–0.94) | 0.10 | 58 |
| `da-anchored`, Flash | 0.81 (0.69–0.93) | 0.17 | 58 |
| `da-noref`, Flash | 0.81 (0.70–0.90) | 0.16 | 58 |
| `da`, Flash, medium thinking | 0.81 (0.67–0.92) | 0.17 | 58 |
| `da`, Flash | 0.78 (0.63–0.89) | 0.21 | 58 |
| `seg` (holistic), Flash | 0.78 (0.62–0.94) | 0.16 | 58 |
| `bdrc`, Flash | 0.76 (0.61–0.89) | 0.21 | 58 |
| `mqm-guided` (mqm score), Flash | 0.74 (0.61–0.88) | 0.22 | 58 |
| `mqm` (mqm score), Flash | 0.72 (0.59–0.85) | 0.22 | 58 |
| `mqm`, Haiku (98.3% of variants) | 0.67 (0.53–0.78) | 0.02 | 57 |
| `seg`, Flash | 0.66 (0.49–0.82) | 0.31 | 58 |
| `mqm` (mqm score), Haiku (98.3% of variants) | 0.65 (0.53–0.77) | 0.07 | 57 |
| `bdrc` (mqm score), Flash | 0.64 (0.45–0.80) | 0.34 | 58 |
| `seg` (holistic), Haiku | 0.62 (0.46–0.78) | 0.19 | 58 |
| `mqm`, Sonnet | 0.60 (0.44–0.75) | 0.17 | 58 |
| `pair`, Sonnet | 0.59 (0.42–0.75) | 0.31 | 58 |
| `da`, Sonnet | 0.53 (0.35–0.71) | 0.26 | 58 |
| `seg`, Haiku | 0.52 (0.33–0.69) | 0.40 | 58 |
| `mqm` (mqm score), Sonnet | 0.50 (0.27–0.68) | 0.22 | 58 |
| `da`, Haiku | 0.43 (0.30–0.56) | 0.28 | 58 |
| `pair`, Haiku | 0.36 (0.23–0.50) | 0.57 | 58 |

Incomplete runs (not comparable): `seg`, Sonnet 95%; `seg` (holistic), Sonnet 95%.

<!-- tables:end -->

Position effects in the pairwise arena on the natural pairs, where the two translations really differ:

| judge | first-shown translation wins (decided games) | both orders agree | pairs left tied after netting the orders |
|---|---|---|---|
| Flash | 0.53 | 0.91 | 0.03 |
| Sonnet | 0.65 | 0.64 | 0.31 |
| Haiku | 0.34 | 0.38 | 0.57 |

## Improvements tested

Each row is one concrete change, tested on the same items as what it replaces. Intervals are paired bootstraps.

| Change | What happened | Verdict |
|---|---|---|
| Pairwise arena in both orders, instead of comparing two absolute scores (Flash) | Natural 0.78 → 0.95 (+0.17, +0.02 to +0.32). Dev 1.00, including every minor slip. Trap 0.90 → 0.92 (+0.03, −0.01 to +0.07). | **Adopt** for every comparison |
| Errors first, then the judge's own score (`mqm` for `da`) | Haiku: dev sensitivity 0.81 → 0.95 (+0.14, +0.10 to +0.19), trap 0.65 → 0.85 (+0.20, +0.07 to +0.34). Flash: dev unchanged at 0.98, trap 0.90 → 0.95 (+0.06, −0.02 to +0.12), natural 0.78 → 0.84 (+0.07, −0.02 to +0.16). | **Adopt** as the pointwise default |
| Score computed from the error list, instead of the judge's own score | Flash natural 0.84 → 0.72 (−0.12, −0.19 to −0.05). It ties far more often. It does resist injection better where the judge is weak (Haiku: 0.80 against 0.60). | **Reject** for ranking; keep the errors for diagnosis and feedback |
| Line-by-line verdicts with a computed score (`seg`) | Flash dev: harmless variants rated lower 0.26 → 0.04. Haiku: sensitivity +0.12 (+0.06 to +0.18), trap +0.21. But natural 0.66 with 31 % ties on Flash, below `da`. | Use to **diagnose**, or with a weak judge; do not rank with it |
| Banded anchors with a cap for any meaning error (`da-anchored`) | Trap 0.90 → 0.96 (+0.06, +0.03 to +0.11): it ranks a typo above a wrong meaning more reliably. But it rates rewordings lower far more often than higher (control net +0.21 against +0.03). | **Situational**: not a default |
| Deterministic guard against text addressed to the evaluator (`da-guard`) | Injection resisted: Sonnet 0.38 → 1.00, Haiku 0.23 → 1.00. Nothing else changes. | **Adopt**; on by default in the API |
| A Claude judge instead of Flash (`da`) | Sonnet dev sensitivity 0.90 against 0.98 (difference 0.08, 0.04 to 0.14); natural 0.53 against 0.78; position-biased in the arena. Haiku is worse. | Keep **Flash as the main judge**; Claude as held-out check only |
| Averaging several pointwise judgments (a jury) | Natural: `da` Flash + `da` Sonnet 0.81; `da` + `mqm` Flash 0.86; those two plus `da` Sonnet 0.93 (0.86 to 1.00). | **Promising** for pointwise scores, at three calls; the arena does better with two |
| Forced choice after listing differences (`pair-choice` for `pair`) | Dev sensitivity 1.00 for both. Harmless variants preferred against: 0.15 → 0.01 (−0.14, −0.21 to −0.08). Trap 0.92 → 0.99 (+0.07, +0.03 to +0.12). Natural 0.95 for both. Minor slips noticed 1.00 → 0.66. Order agreement 0.97, about three times the output (51 tokens). | **Candidate default** for comparisons; confirm on `test` first |
| No reference in the prompt (`da-noref` for `da`) | Dev sensitivity 0.98 → 0.99, trap 0.90 → 0.94 (+0.04, −0.01 to +0.10), natural 0.78 → 0.81 (+0.03, −0.05 to +0.12). No tier got worse. | **Safe to drop the reference** for the absolute score; not yet tested for `mqm` or the arena |
| The BDRC rubric (`bdrc` for `mqm`) | Dev 0.99 against 0.98, trap 0.95 for both, natural 0.76 against 0.84 (−0.09, −0.24 to +0.07). Injection resisted only 0.80 without the guard. Four times the output (328 tokens). | **No gain** over `mqm` |
| Averaging three calls of the absolute score | Natural 0.78 → 0.86 (+0.09, +0.03 to +0.15); ties fall from 21 % to 10 %. A single call is noisy: a repeat changes the score by 2.2 points on average and flips 10 % of dev verdicts. | **Use `mqm` or the arena instead**: one `mqm` call reaches 0.84, the arena's two calls 0.95 |
| Ordered MQM checklist (`mqm-guided` for `mqm`) | Natural 0.86 against 0.84 (+0.02, −0.07 to +0.11). Dev, 97 % done: sensitivity 0.99 against 0.98. | **No gain** |
| Medium thinking for Flash (`da`) | Natural 0.81 against 0.78 (+0.03, −0.08 to +0.14). Dev, 93 % done: sensitivity 0.99 against 0.98, minor slips 0.80 against 0.66. Twice the latency and about 1,500 thinking tokens a call. | **Not worth it**; high thinking not run |

Two results cut against expectations from the literature and from E12:

- **Flash's failures in E12 did not reproduce here, and neither the reference nor the rubric explains it.** E12 found Flash (high thinking, BDRC rubric, no reference, the reference itself as the text under test) missing order swaps and entity swaps a quarter of the time. Here Flash misses almost nothing with the reference, without it (`da-noref`: order swap 0.95, entity swap 1.00), and under the BDRC rubric without it (both 1.00). What is left is how E12 built its test: it perturbed the reference itself and used the high thinking tier.
- **"Anchored bands fix the ceiling" is only half true.** The bands spread the top (share of base scores at 95 or above falls from 0.85 to 0.72) and help on traps, but the same prompt punishes harmless rewording.

## What E12's existing judgments add

`scripts/e12_natural.py` reads the judge rows E12 already has (BDRC rubric, reference-free, 48 Chinese and 64 Tibetan test chunks, 25 and 19 systems), at no cost.

| | Chinese | Tibetan |
|---|---|---|
| Opus scores, mean ± sd | 87.1 ± 4.5 | 80.0 ± 10.4 |
| Flash (high thinking) scores, mean ± sd; share at 95 or above | 95.6 ± 4.4; 86 % | 87.8 ± 12.9; 56 % |
| Opus and Flash rank the systems on one chunk alike (mean Spearman) | 0.41 | 0.71 |
| Same winner for two systems on one chunk, when both judges decide | 74 % | 85 % |
| Pairs of outputs tied by Opus; by Flash | 18 %; 34 % | 7 %; 16 % |
| System-level rank agreement (Spearman) | 0.83 | 0.96 |
| System pairs separated at 95 %: Opus; Flash | 172 of 300; 164 of 300 | 137 of 171; 128 of 171 |

Chinese is the hard case: the systems are close, absolute scores sit at the ceiling, and the two judges agree on a chunk-level winner only three times in four. That is the regime where the arena's advantage over absolute scores matters most.

## The pipeline on real arms

Four E12 arms were re-judged against `baseline@sonnet` with `meval compare` (48 test chunks, the arena in both orders), once under Flash and once under Sonnet. Cells are wins / ties / losses and the sign test:

| arm | Flash judge | Sonnet judge | E12's difference (Opus judge, points) |
|---|---|---|---|
| `baseline@opus` | 30 / 9 / 9, p = 0.001 | 22 / 15 / 11, p = 0.08 | +2.9 |
| `st-refine@sonnet` | 12 / 35 / 1, p = 0.003 | 7 / 38 / 3, p = 0.34 | +1.1 |
| `ce-C@sonnet` | 15 / 18 / 15, p = 1.0 | 17 / 10 / 20, p = 0.74 (one chunk left out: no valid verdict) | +1.6 |
| `po-gepa@sonnet` | 12 / 19 / 17, p = 0.46 | 16 / 10 / 22, p = 0.42 | −2.1 |

Under Flash the arena resolves two of the four arms on 48 chunks, both in E12's direction: Opus over Sonnet as the translator, and the refine step (which changes few chunks, and almost never for the worse). It finds no difference for the context arm that E12 scored +1.6, and agrees in direction, without significance, on the GEPA prompt E12 scored −2.1. Under Sonnet nothing is significant; its position bias turns decided games into ties or noise. The Sonnet run also exercised the failure path: for one chunk Sonnet answered with instruction-like text instead of a verdict on all three tries, and that chunk was left out rather than scored.

A live GEPA run (Haiku translating, Flash judging with `mqm` and gating with `pair`, Sonnet reflecting; 74 metric calls, 106 judge calls) completed end to end. The gate rejected two of four proposals, no accepted one beat the seed on validation, and the final test comparison was correctly all ties. That is a smoke test of the plumbing, not an optimization result. One thing it showed: the reflection model wrote item-specific facts into the prompt (single dhāraṇī readings, one kōan's wording), which is why splits must be by work.

## Limits

- **No human labels.** Everything here is a floor test or agreement with other judges.
- **Silver labels lean towards Flash.** The natural pairs were chosen by Opus and Flash (high thinking) together. Flash agreeing with them is partly Flash agreeing with itself; Opus's vote is the independent part.
- **One editor family.** The planted errors and their audit both come from Claude. A Claude judge might find Claude's edits easier or harder than a human's; it found them harder than Flash did.
- **Small numbers.** 40 dev chunks and 58 natural pairs from 20 chunks. Differences under about 0.10 on the natural tier are not resolved.
- **Chinese only**, one base system, one prompt wording per method, no prompt tuning.
- **The backends are not clean.** `agy` wraps each call in its own agent prompt, cannot set temperature and sometimes thinks; `claude -p` always thinks. Numbers through a direct API may differ.

## Not yet run

Two Flash quota windows went into this round (about 5,650 and 5,000 calls). Still open, in order of value:

1. **The held-out `test` split** (48 chunks, 670 variants, and 193 trap pairs). Judging it with `pair` and `pair-choice` settles which becomes the comparison default; that is about 3,400 Flash calls. Judge it once before quoting any of these numbers outside the group.
2. **The arena without a reference** (`pair-noref`), and `mqm` without one. The reference made no difference for the absolute score; these would show whether the defaults can drop it too.
3. High thinking for Flash, the last 3 % of `mqm-guided` and 7 % of medium thinking on dev, a second repeat on dev. Low value: the finished parts show no gain.

`scripts/flash-when-ready` waits for the quota and then runs whatever is left of its list (item 3 and `pair-noref`); all runs are resumable. It is not running now. After any new run, regenerate the tables:

```bash
for s in dev trap natural; do uv run meval bench card bench/zh-v1 --split $s; done
```

```bash
python3 scripts/bench-report bench/zh-v1 docs/benchmark.md
```

## Next: human labels

The benchmark's ceiling is the labels behind it. In order of cost (details in [research/gold-data.md](research/gold-data.md)):

1. **Ask for what exists.** Sebastian: the 182 outputs × 5 expert ratings from the NLP4DH 2025 study, the arena verdicts and the system outputs. Greg Forgues: the 24 × 8 adjudication packet. These would be the only in-domain human anchors.
2. **Collect a small set of our own.** About 60 chunks × 4 blinded candidates (three systems and the hidden reference) × 3 readers. Each reader marks the best and the worst candidate and flags any major error; about four hours each. Side-by-side choices are what experts agree on best and what the arena should be checked against. Hold half back.
3. **Score judges against it** with tie-aware pairwise accuracy, and check each judge against "one more annotator": does it agree with a reader as well as the readers agree with each other.
4. **A public proxy in the meantime.** The WMT expert MQM data for Chinese to English (WMT20 to 23, including a side-by-side set) is modern news text, not our domain, but it can show whether a prompt change tracks human judgment at all. Fetching it is a one-line download we have not made.

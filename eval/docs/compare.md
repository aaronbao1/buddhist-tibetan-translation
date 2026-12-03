# Two evaluators, side by side

Written 2026-11-10. Sources and claim-by-claim provenance: [research/sebastian.md](research/sebastian.md), [research/forgues.md](research/forgues.md). Our design choices for the first one: [design.md](design.md).

Both tools read the same run directory (`items.jsonl` with `{id, lang, src, ref, ctx?}`, and `systems/<name>.jsonl` with `{id, hyp}`) and write under `judges/<judge>/`, so they can be run separately on the same data.

## Designs

| | Sebastian Nehrdich (`meval`, `src/mitra_eval`) | Gregory Forgues / BDRC (`bdrc-eval`, `src/bdrc_eval`) |
|---|---|---|
| What it answers | Which system is better (ranking) | How good is each translation, and what is wrong with it |
| Judge inputs | Source, human reference, preceding source context if present, and one candidate (absolute) or two candidates (arena). System names are hidden. | Source and one candidate. No reference, no context, no glossary. The metadata block names the system, so the judge is not blind (`--blind` removes it). |
| Prompt | Ours, written from his email and leaderboard page; his prompt is not public. Absolute follows GEMBA-DA (reference-based). MQM follows GEMBA-MQM categories, errors before score. Pairwise asks for a 1–100 score for each of two translations. | His v1 production prompt, unchanged for Tibetan and sha256-pinned. For Chinese only the language name is substituted. One holistic score, four dimension scores, three flags, an MQM error list and a rationale, all in one JSON reply. |
| Scale | 1–100 per translation. Arena verdict: higher score wins, equal scores tie. | `score_overall` 0–100 ("publication-ready" to "unusable"). Dimension scores are diagnostic and do not feed the overall score. |
| Validation | Lenient: first JSON object in the reply; 0 is raised to 1. | Fail closed, as in his runner: any missing key, extra key, out-of-range score or bad enum rejects the reply. No clamping. Three attempts, then the row is missing. |
| Aggregation | Bradley–Terry maximum likelihood on the Elo scale (field mean 1500), 95 % interval from resampling items. Absolute mode: mean with a bootstrap interval. | v1: pooled mean over judge rows. v1.1 (default): mean of the judges per passage, then mean over passages, with a 95 % interval from resampling passages. No pairwise step, no Elo. |
| Judges | One judge per run; `meval agree` compares two. Smoke runs used `agy:gemini-3.8-flash-low` and `agy:gemini-4-argon-low`. The `claude-cli:` judge thinks even at `--effort low` (see Blockers). | His design uses two judges from different families and averages them. Default `agy:gemini-3.8-flash-low`; pass two to `report --judges` once a second zero-reasoning judge is available. |
| Judge calls per item, S systems | Absolute: S. Arena: S(S−1)/2 with `--orders random`, S(S−1) with `--orders both` (default). | S per judge, so 2S for his two-judge setup. |
| Calls for 3 / 10 / 50 systems | Arena, both orders: 6 / 90 / 2,450. Absolute: 3 / 10 / 50. | Two judges: 6 / 20 / 100. |
| Cost per item, 3 systems, Gemini 3.8 Flash at list price ($0.75 per million input tokens, $3.75 per million output; see note below) | Absolute: 3 calls, 25,826 input and 21 output tokens as measured, **$0.020 per item**. Arena, both orders: 6 calls, 51,358 input and 108 output tokens, **$0.039 per item** (half that with `--orders random`). On the direct API, without the CLI's overhead, about $0.002 and $0.004. | 3 calls, 25,790 input and 756 output tokens as measured, **$0.022 per item** per judge. On the direct API about $0.005. His two-judge setup costs the sum of two judges. |
| Prompt size per call (measured on the smoke slice) | About 2,400 characters absolute, 3,200 pairwise; the reply is one or two numbers. | About 2,650 characters; the reply is a full JSON record (about 1,400 characters stored per row with Opus), so output cost dominates. |
| Reasoning | None. `agy:gemini-3.8-flash-low` was audited at zero thinking tokens on every smoke call; the `gemini:` API backend sends `thinkingBudget: 0` and `anthropic:` sends no thinking parameter. The `claude-cli:` backend does not qualify: Opus 5.5 thinks even at `--effort low` (see Blockers). | Same backends, same rule. His own runs sent no reasoning field and used temperature 0 through OpenRouter. |
| What is ours, not theirs | The prompts, the tie rule, the weak prior in the fit, the bootstrap details, chrF-based item selection, the injection guard. | The language substitution, the backends, the v1.1 interval, `--blind`. Listed in research/forgues.md §10. |

Cost note. Token counts are the ones `agy` returned for the smoke calls, stored in the call cache (`~/.cache/mitra-eval`). The smoke runs themselves were not billed per token (`agy` runs on a login), so the dollar figures are those tokens priced at the Gemini 3.8 Flash list rate of $0.75 per million input and $3.75 per million output tokens. That rate comes from third-party pricing pages (for example https://eesel.ai/blog/gemini-3-8-flash-pricing and https://pricepertoken.com/pricing-page/model/google-gemini-3.8-flash), which also say it is an introductory rate that doubles on 2027-01-01; check https://ai.google.dev/gemini-api/docs/pricing before budgeting. `agy` adds about 7,700 input tokens of its own to every call (measured on a one-line prompt), which is most of the input; the "direct API" figures subtract that overhead and are estimates. For scale, Sebastian's commit message reports about $0.6 per 10,100 arena comparisons with the cheaper gemini-3.1-flash-lite.

## Run each one separately

Shared setup (once):

```bash
uv sync
uv run meval import-e12 runs/e12-zh-test --cw ../chinese-workflow --lang zh --split test --arms baseline@flash baseline@opus baseline@sonnet
```

Sebastian's evaluator:

```bash
uv run meval score runs/e12-zh-test --limit 8 --judge agy:gemini-3.8-flash-low
uv run meval arena runs/e12-zh-test --limit 8 --judge agy:gemini-3.8-flash-low
uv run meval elo   runs/e12-zh-test --judge agy:gemini-3.8-flash-low
```

Add `--mqm` to `score` for error annotations, `--orders random` to `arena` for his one-order arena, and `--dry-run` to either to print the call count first. To compare two judges, run `arena` with each and then `uv run meval agree runs/e12-zh-test --judges <judge1> <judge2>`.

Forgues's evaluator:

```bash
uv run bdrc-eval judge  runs/e12-zh-test --limit 8 --judge agy:gemini-3.8-flash-low
uv run bdrc-eval report runs/e12-zh-test --judges agy:gemini-3.8-flash-low
```

`--blind` hides the system name, `--dry-run` prints the call count, `report --method v1` gives his pooled v1 mean.

Tests for both (no model calls):

```bash
uv run pytest
```

Expected: all pass (297 as of 2026-11-11, including the benchmark and API tests).

## Smoke results (2026-11-10)

Slice: E12 Chinese test set, first 8 items by id, three systems (`baseline@flash`, `baseline@opus`, `baseline@sonnet`). Eight items is a plumbing check: the intervals overlap and no ranking here is a finding.

Both tools were run end to end with the judge `agy:gemini-3.8-flash-low`: 96 judge calls, none failed, none retried. Every one of them is audited for reasoning in `runs/e12-zh-test/judges/agy_gemini-3.8-flash-low/reasoning-audit.jsonl`:

- `meval score` (24 calls): at most 7 output-plus-thinking tokens per call, which is the `{"score": N}` reply alone.
- `meval arena` (48 calls): at most 18 output-plus-thinking tokens per call, which is the two-score reply alone.
- `bdrc-eval judge` (24 calls): the backend stores output and thinking tokens as one sum, so the 24 prompts were sent again and the raw `agy` usage recorded. All 24 returned `thinking_tokens: 0`.

**Sebastian (`meval`), judge `agy:gemini-3.8-flash-low`**

| system | absolute mean (1–100) | 95 % CI | Elo | 95 % CI | arena win rate |
|---|---|---|---|---|---|
| baseline@opus | 97.00 | 96.25–97.75 | 1583 | 1486–1675 | 0.67 |
| baseline@flash | 96.25 | 94.88–97.50 | 1538 | 1468–1628 | 0.58 |
| baseline@sonnet | 95.75 | 94.12–97.50 | 1379 | 1291–1436 | 0.25 |

Arena: 48 comparisons (both orders), tie rate 0.40, first-position win rate 0.55 over decided games, the two orders agreed on 71 % of pairs. Calls: 24 absolute + 48 arena.

**Forgues (`bdrc-eval`), judge `agy:gemini-3.8-flash-low`, `score_overall` (0–100), v1.1 aggregation**

| system | overall | 95 % CI | adequacy | terminology | doctrine | style | MQM errors per translation |
|---|---|---|---|---|---|---|---|
| baseline@opus | 96.75 | 95.9–97.6 | 97.00 | 97.00 | 96.75 | 96.25 | 0.00 |
| baseline@flash | 95.25 | 92.8–96.9 | 95.75 | 95.62 | 95.12 | 95.12 | 0.12 |
| baseline@sonnet | 93.50 | 90.1–96.5 | 93.62 | 95.25 | 94.25 | 93.50 | 0.50 |

No critical-failure, omission or addition flags. Calls: 24.

What the smoke run shows:

- Both tools run end to end on the same directory and put the three systems in the same order on this slice.
- Flash scores sit at 93–97 in both tools, which matches the ceiling effect already recorded for Flash on Chinese.
- Flash tied 40 % of arena comparisons and reversed its verdict in 29 % of pairs when the order was swapped.

### Second judge: `agy:gemini-4-argon-low`

Added after the first pass, at Aaron's choice (a second Gemini judge instead of Claude). Same slice, same commands with `--judge agy:gemini-4-argon-low`. 96 calls, none failed. Each call's usage was logged through `scripts/agy-audit` to `runs/e12-zh-test/judges/agy_gemini-4-argon-low/agy-usage.jsonl`: all 96 report `thinking_tokens: 0`.

**Sebastian (`meval`), judge `agy:gemini-4-argon-low`**

| system | absolute mean (1–100) | 95 % CI | Elo | 95 % CI | arena win rate |
|---|---|---|---|---|---|
| baseline@opus | 96.75 | 96.25–97.38 | 1683 | 1581–1915 | 0.84 |
| baseline@flash | 96.62 | 96.12–97.25 | 1433 | 1312–1551 | 0.38 |
| baseline@sonnet | 94.75 | 93.25–96.25 | 1384 | 1199–1515 | 0.28 |

Arena: 48 comparisons (both orders), tie rate 0.08, first-position win rate 0.50, the two orders agreed on 88 % of pairs.

Agreement between the two arena judges (`meval agree`, 48 shared comparisons): same verdict on 56 % of comparisons including ties, 79 % where both judges picked a winner; the Elo order of the three systems is identical (Spearman 1.0, on three systems).

**Forgues (`bdrc-eval`), `score_overall`, v1.1 aggregation**

| system | Argon judge | 95 % CI | Flash judge | 95 % CI | both judges | 95 % CI |
|---|---|---|---|---|---|---|
| baseline@opus | 96.62 | 96.0–97.1 | 96.75 | 95.9–97.6 | 96.69 | 96.0–97.3 |
| baseline@flash | 94.62 | 92.5–96.5 | 95.25 | 92.8–96.9 | 94.94 | 92.8–96.7 |
| baseline@sonnet | 91.38 | 87.4–95.6 | 93.50 | 90.1–96.5 | 92.44 | 88.9–96.0 |

No flags from either judge. Argon listed 0.1–1.3 MQM errors per translation, Flash 0–0.5. The two-judge report is `runs/e12-zh-test/bdrc-report.md`.

What the second judge adds:

- Argon is the steadier arena judge on this slice: 8 % ties against Flash's 40 %, no first-position preference (0.50 against 0.55), and 88 % order consistency against 71 %.
- Both of these judges are Gemini models; the cross-family check is the Opus judge in the next section.

### Cross-family judge: `agy:claude-opus-5-5-low`

Added last, with Aaron's approval. `agy` also serves Claude models, and unlike the `claude` CLI it ran Opus 5.5 with no reasoning: four probe calls on a real judge prompt showed `thinking_tokens: 0` and response-only steps in the stream. Every call was logged through `scripts/agy-audit` to `runs/e12-zh-test/judges/agy_claude-opus-5-5-low/agy-usage.jsonl`; all 48 completed calls report `thinking_tokens: 0`.

| system | `meval score`, absolute (1–100) | 95 % CI | `bdrc-eval`, overall (0–100) | 95 % CI | MQM errors per translation |
|---|---|---|---|---|---|
| baseline@opus | 89.25 | 87.50–90.88 | 88.38 | 86.2–90.4 | 2.25 |
| baseline@flash | 88.88 | 86.75–91.00 | 86.00 | 82.8–89.0 | 2.75 |
| baseline@sonnet | 85.25 | 80.50–89.25 | 84.00 | 79.8–88.5 | 2.75 |

- Opus puts the systems in the same order as both Gemini judges, in both tools.
- Opus scores about 7–10 points lower than the Gemini judges and lists 2–3 errors per translation where they list at most 1.3, so it is off the ceiling that Flash and Argon sit at.
- The BDRC report averaging Opus and Flash (his cross-family two-judge design) is `runs/e12-zh-test/bdrc-report.md`: 92.56 / 90.62 / 88.75.

**The Opus arena did not run.** Exact blocker: after the 48 score and BDRC calls, every arena call returned `RESOURCE_EXHAUSTED (code 429): Individual quota reached ... Resets in 4h53m` (seen 2026-11-10; 145 failed attempts, none of which produced a judgment). The run is resumable. After the quota resets:

```bash
MEVAL_AGY_BIN=$PWD/scripts/agy-audit MEVAL_AGY_AUDIT=$PWD/runs/e12-zh-test/judges/agy_claude-opus-5-5-low/agy-usage.jsonl uv run meval arena runs/e12-zh-test --limit 8 --judge agy:claude-opus-5-5-low
```

```bash
uv run meval elo runs/e12-zh-test --judge agy:claude-opus-5-5-low
```

```bash
uv run meval agree runs/e12-zh-test --judges agy:gemini-4-argon-low agy:claude-opus-5-5-low
```

The dry-run count for the missing step is 48 calls (`meval arena ... --dry-run`).

**Opus through the `claude` CLI: tried and discarded.** Before the `agy` route was found, `bdrc-eval` was run with `claude-cli:claude-opus-5-5` (24 calls). A probe then showed that Opus 5.5 through the `claude` CLI emits a thinking block on these prompts at `--effort low`, and still does with `MAX_THINKING_TOKENS=0` and with `alwaysThinkingEnabled: false`. Those rows broke the no-reasoning rule, so they were deleted from `runs/` and are not results. (The replies remain in the call cache, `~/.cache/mitra-eval`.)

Call count: the original cap of 150 covered 96 Flash judge calls of record, 24 discarded Opus calls, 5 probe calls and 24 Flash audit re-runs (149). The second judge was run on a further budget Aaron approved on 2026-11-10: 1 probe and 96 judge calls. The Opus-through-`agy` judge was run on a third approval the same day: 4 probes and 48 completed judge calls, plus the failed arena attempts.

Outputs: `runs/e12-zh-test/judges/agy_gemini-3.8-flash-low/` and `.../agy_gemini-4-argon-low/` each hold `scores.jsonl`, `arena.jsonl`, `leaderboard.md` (Sebastian) and `bdrc.jsonl`, `bdrc-report.md` (Forgues).

## Blockers and limits

- **Zero-reasoning Claude judge: use `agy:claude-opus-5-5-low`, not `claude-cli:`.** The `claude` CLI cannot turn thinking off for Opus 5.5 (`--effort` has no "none"; `MAX_THINKING_TOKENS=0` and `alwaysThinkingEnabled: false` were both tried). Through `agy` the same model ran with zero thinking tokens, but on a small individual quota: it was exhausted after 48 judge calls, so the Opus arena is still to run (see above). The `anthropic:` API backend needs `ANTHROPIC_API_KEY`, which is not set.
- **No `GEMINI_API_KEY` either**, so Gemini runs through `agy`. It reported zero thinking tokens, but it adds about 7,000 input tokens of its own per call and cannot set temperature. With a key, `--judge gemini:<model>` sends `thinkingBudget: 0` and temperature 0.
- **`src/mitra_eval` is unchanged, with four known bugs.** Writing the tests exposed them; the research did not contradict the code, so the code was left as it was. The fixes are in [mitra_eval-bugfixes.patch](mitra_eval-bugfixes.patch) and their four regression tests are in `tests/mitra_eval/known_bugs.py`, which the default run does not collect. To apply: `git apply docs/mitra_eval-bugfixes.patch`, then `uv run pytest tests/mitra_eval/known_bugs.py` (4 pass with the patch, 4 fail without). The bugs: `meval elo --boots 0` crashes on a multi-language run; `elo.fit` crashes with no systems (so `leaderboard([])` and `agree` on disjoint judges crash); `meval elo --systems` filters the board but not the header statistics; MQM categories are matched case-sensitively. None affects the smoke results. The patch also rewords one docstring in `prompts.py` that attributes the two-score arena format to the public page instead of the email.
- The CLI backends cannot set temperature either; Forgues ran at temperature 0.
- Sebastian's judge prompt and arena code are not public, and Forgues's v1.1 prompt and statistics code are not public. Questions for each are listed at the end of the two research files.
- Forgues's repositories declare no licence. His prompt is copied into `src/bdrc_eval/prompts.py` and research/forgues.md §11 for private use; ask him before publishing either.
- Forgues's rubric was written for Tibetan. Using it on Chinese with the language name swapped is our extension.

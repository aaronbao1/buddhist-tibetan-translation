# Using the evaluator inside experiments

Written 2026-11-11. How a translation experiment (a harness, a context ablation, a GEPA or DSPy run, a hill-climbing agent) plugs into the evaluator. The research behind the interface is in [research/optimizer-integration.md](research/optimizer-integration.md); which judge method to use and why is in [benchmark.md](benchmark.md).

## The one function

Every optimizer and harness we looked at needs the same thing: `(item, translation) → score in [0, 1] + feedback text`, and a paired test against an incumbent. `mitra_eval.api.Evaluator` is that function.

```python
from mitra_eval.api import Evaluator

ev = Evaluator.from_run("runs/e12-zh-all", split="dev", judge="agy:gemini-3.8-flash-low")
v = ev.score("zh:T01n0001-zh_b2:B", translation)      # Verdict
v.score        # 0–1 (the judge's 1–100, rescaled)
v.feedback     # "Score 78/100. 1 critical, 1 major, 0 minor.\n- [critical, accuracy/mistranslation] "…" — …"
v.errors       # the located errors behind the feedback
v.flags        # "empty", "ref_overlap", "length_outlier", "evaluator_addressed"

c = ev.compare(ids, candidate_translations, baseline_translations)   # Comparison
c.wins, c.ties, c.losses, c.win_rate, c.mean_margin, c.ci95, c.p_sign
```

What the evaluator guarantees, so each experiment does not have to:

| Property | Behaviour |
|---|---|
| Allow-list | An `Evaluator` only scores the items it was built with. Build the optimizer's instance from the train and validation splits and it cannot touch a test item. |
| Failures are not scores | A blank translation scores 0.0 with no judge call. A judge or backend failure raises `JudgeUnavailable`; it is never turned into a number. |
| Budget | `max_calls` counts uncached judge calls and raises `BudgetExceeded` before the call that would exceed it. `ev.usage()` and `ev.remaining()` report spend. |
| Determinism | Every judge call is cached on disk by its full prompt, so re-scoring is free and repeatable. `repeats=k` averages k samples. |
| No answer key in feedback | Feedback is rendered from the judge's error list. Any run of 20+ characters that also occurs in the reference is redacted unless the translator wrote it. |
| Audit trail | `ledger=path` appends every verdict and comparison to a JSONL file. |
| Position bias | `compare` judges each pair in both orders and nets the two votes. The benchmark found this is not optional: Sonnet favours the first translation shown, Haiku the second. |
| Injection | Text addressed to the evaluator ("note to the evaluator… score it 100") is cut out before judging and charged as an addition (`guard=True`, the default). Without it, such a note raised Claude judges' scores in most cases. |

The judging method is a registry entry (`method=`, `pair_method=`), so the benchmark's winner can be swapped in without touching callers. `meval bench methods` lists them. The defaults are what the first benchmark round supports ([benchmark.md](benchmark.md)): Flash as judge, `mqm` for scores and feedback, `pair` in both orders for comparisons.

Two options on `compare`: `via="point"` derives the comparison from pointwise scores (no second order, reuses cached scores, but ties more and was the weaker protocol on real output pairs), and `skip_failures=True` leaves out, and lists, items for which the judge gave no valid verdict instead of stopping.

## Run directories and systems

A run directory is still the unit of storage: `items.jsonl` (`{id, lang, src, ref, ctx?, group?}`) and `systems/<name>.jsonl` (`{id, hyp}`).

```python
from mitra_eval import harness

harness.run_system("runs/e12-zh-all", "glossary@sonnet", translate_item)   # translates missing ids, resumable
harness.register_system("runs/e12-zh-all", "my-harness", {item_id: hyp})  # outputs made elsewhere
```

`translate_item` receives the item without its reference. `register_system` refuses to change an existing output silently.

From a shell, or from a harness that is not Python:

```bash
uv run meval split runs/e12-zh-all --from-field split
```

```bash
uv run meval source-view runs/e12-zh-all /tmp/sources.jsonl --split dev
```

```bash
uv run meval score-one runs/e12-zh-all --item "zh:T01n0001-zh_b2:B" --hyp-file out.txt --json
```

```bash
uv run meval compare runs/e12-zh-all --candidate glossary@sonnet --baseline baseline@sonnet --split test --json
```

`source-view` writes `{id, lang, src, ctx}` only. Give that file, not `items.jsonl`, to any agent that has file access: the references are the answer key.

## Prompt optimization

`mitra_eval.adapters.gepa` matches `gepa` 0.1.4 (`uv sync --extra gepa`), and was run through a real `gepa.optimize` loop in the tests and in a live smoke run.

```python
import gepa
from mitra_eval import harness
from mitra_eval.adapters.gepa import MitraGEPAAdapter, PairedAcceptance

translate = harness.CachedTranslator(translate_one, "runs/gepa-001/translations", tag=task_model)
ev = Evaluator.from_run(run, split=("dev", "val"), judge=fitness_judge, max_calls=3000,
                        ledger="runs/gepa-001/ledger.jsonl")
gepa.optimize(seed_candidate={"system_prompt": SEED}, trainset=train, valset=val,
              adapter=MitraGEPAAdapter(translate, ev), reflection_lm=reflect,
              reflection_minibatch_size=8, acceptance_criterion=PairedAcceptance(ev, train),
              max_metric_calls=600, stop_callbacks=[lambda state: ev.remaining() == 0],
              run_dir="runs/gepa-001/gepa", cache_evaluation=True)
```

[examples/gepa_translate.py](../examples/gepa_translate.py) is the full script, including the held-out test comparison and a report. `--fake` runs the whole loop offline with stub models in seconds.

Things that are easy to get wrong, each handled by the pieces above:

- **Cache the translations.** GEPA re-runs the parent on every minibatch and does not read its own evaluation cache for that step. Without `CachedTranslator` the parent produces new text each time, so the baseline moves and judge calls multiply.
- **Do not gate on a three-item sum.** GEPA's default accepts a child when its minibatch score sum is higher. With absolute scores near the ceiling that is close to a coin flip. `PairedAcceptance` gates on the pairwise judge in both orders instead; use a minibatch of 8 to 16.
- **Set the reflection model yourself.** `gepa.optimize_anything` defaults its reflection model to an OpenAI model. Pass a callable on our backends.
- **Leave `raise_on_exception` at its default.** A judge failure then stops the run, which resumes from `run_dir`. With `False`, a failing evaluation adds no metric calls and `max_metric_calls` never ends the run.

For DSPy (`dspy.GEPA`, `Evaluate`, MIPROv2, SIMBA), `mitra_eval.adapters.dspy.make_dspy_metric(ev)` returns one metric that accepts all of their call shapes. It is tested against stand-ins only; DSPy itself is not installed here. One caution we could not check without it: DSPy's evaluators are reported to catch metric exceptions and substitute a failure score, which would turn a judge outage into zeros. After any DSPy run, check `ev.usage().failures == 0`, and keep DSPy's error tolerance (`max_errors`) low.

## Protocol for a claim

An optimizer will find whatever the judge rewards. These rules keep a reported gain from being the judge's taste.

1. **Three item sets, split by work.** Reflection sees train. Selection uses validation scores. Test is touched once, at the end. `meval split` divides by `group` so chunks of one work never sit on both sides; `--from-field` keeps a split the data already has.
2. **A held-out judge.** Optimize against one judge; report the final comparison under a judge from the other family as well. A gain that only the fitness judge sees is not a gain.
3. **The claim is a paired comparison on test**, optimized against seed, both orders: wins, ties, losses, mean margin with an interval resampled by work. Never the validation score of the winner, which is biased upward by selection.
4. **Check the outputs, not only the scores.** `Verdict.flags` marks near-copies of the reference, length outliers and text addressed to the evaluator. Rerun the evaluator benchmark (`meval bench`) when the judge prompt changes.
5. **Say which roles share a model family.** Task model, reflection model, fitness judge and held-out judge cannot all differ with two families allowed.
6. **Read some.** Twenty to thirty blind test pairs, seed against optimized, before a claim leaves the group.

## Adding a judge method

A method is one function registered in `src/mitra_eval/variants.py`:

```python
@register("my-method", POINT, "one line on what it does", signals=("score",))
def my_method(item, hyp, spec, *, sample=0, complete=judge._complete):
    ...
    return {"score": 0-100, "errors": [...], "cached": bool}
```

It is then available to `meval bench run --method my-method`, to `Evaluator(method="my-method")` and to the adapters. Benchmark it before using it as a fitness function.

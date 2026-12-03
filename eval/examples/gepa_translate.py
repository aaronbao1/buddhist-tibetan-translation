"""GEPA prompt optimization of a one-prompt translator, with mitra_eval as the fitness function.

    uv sync --extra gepa
    uv run python examples/gepa_translate.py runs/e12-zh-all --out runs/gepa-001 --max-metric-calls 600
    uv run python examples/gepa_translate.py --fake             # every model is a deterministic stub: seconds, offline

Four roles; with two model families they cannot all differ, so every report must say which coincide:

  --task            translates one chunk with the candidate's `system_prompt` (one call, no tools)
  --judge           fitness judge: MQM score and feedback for GEPA, and the pairwise gate (PairedAcceptance)
  --reflection      rewrites the prompt from the feedback. Always one of our backends (Claude or Gemini): gepa's
                    string form goes through LiteLLM, and `optimize_anything` defaults to an OpenAI model.
  --heldout-judge   judges only the final test comparison; it never sees the optimization

The protocol follows docs/research/optimizer-integration.md: splits by work (train feeds reflection, val picks the
candidate, test is touched once at the end), both caches on (translations here, judge calls in backends), the
paired judge for accept/reject, and the result is `compare(optimized, seed)` on test, never the validation score
of the winner. Rerunning with the same --out resumes: gepa reloads its state and both caches make the replay free.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import gepa

from mitra_eval import backends, data, harness, prompts
from mitra_eval.adapters.gepa import MitraGEPAAdapter, PairedAcceptance
from mitra_eval.api import DEFAULT_JUDGE, BudgetExceeded, Evaluator, JudgeUnavailable

SEED_PROMPT = "You translate Classical Chinese Buddhist texts into English. Translate the passage faithfully."
USER = '{ctx}Translate this {lang} passage into English. Return only the translation.\n\n"""\n{src}\n"""'
CTX = 'Preceding source context (for orientation only; do not translate it):\n"""\n{ctx}\n"""\n\n'
REFLECT_SYSTEM = ("You improve the instructions given to a machine translator of Buddhist texts. Do what the "
                  "request says and return the new instructions inside one ``` block.")


def user_prompt(item: dict) -> str:
    ctx = CTX.format(ctx=item["ctx"]) if item.get("ctx") else ""
    return USER.format(ctx=ctx, lang=prompts.LANG.get(item["lang"], item["lang"]), src=item["src"])


# ------------------------------------------------------------------------------------------- --fake: a toy world
# A six-word language. The stub translator uses the standard gloss only when its system prompt asks for standard
# terms; the stub judges penalise every non-standard gloss; the stub reflection LM reads that feedback and adds
# the rule. So one GEPA step finds the improvement, and later proposals change nothing and are rejected by the
# paired gate.

GLOSS = {"苦": ("suffering", "bitterness"), "空": ("emptiness", "sky"), "無我": ("non-self", "no me"),
         "涅槃": ("nirvana", "extinction"), "法": ("dharma", "law"), "定": ("concentration", "fixing")}
RULE = "Use the standard English terms for Buddhist technical vocabulary."
_BLOCK = re.compile(r'"""\n(.*?)\n"""', re.S)


def fake_run(run: Path) -> None:
    """24 chunks in 8 works, each a few glossary words; the reference uses the standard glosses."""
    rng, items = random.Random(0), []
    for k in range(24):
        words = rng.sample(sorted(GLOSS), 3)
        items.append({"id": f"toy:{k:02d}", "lang": "zh", "src": " ".join(words), "ctx": "", "group": f"work{k // 3}",
                      "ref": "The teaching of " + ", ".join(GLOSS[w][0] for w in words) + "."})
    data.write_jsonl(run / "items.jsonl", items)


class FakeModels:
    """Stands in for backends.complete as the task model, both judges and the reflection LM. Like the real one it
    answers a repeated prompt from a cache, and says so through `is_cached`, so the judge budget counts new work."""

    def __init__(self):
        self.cache: dict[tuple, str] = {}

    def is_cached(self, spec, system, user, sample=0) -> bool:
        return (spec, system, user, sample) in self.cache

    def __call__(self, spec: str, system: str, user: str, *, sample: int = 0, **kw):
        key = (spec, system, user, sample)
        cached, text = key in self.cache, self.cache.get(key) or self.reply(spec.split(":")[1], system, user)
        self.cache[key] = text
        return SimpleNamespace(text=text, cached=cached, input_tokens=len(user) // 4, output_tokens=len(text) // 4,
                               seconds=0.0)

    @staticmethod
    def reply(role: str, system: str, user: str) -> str:
        if role == "task":
            good = "standard" in system.lower()
            return "It teaches " + " and ".join(GLOSS[w][0 if good else 1] for w in _BLOCK.findall(user)[-1].split())
        if role == "reflect":
            current = user.split("```")[1].strip()
            seen_bad = any(f'"{bad}"' in user for _, bad in GLOSS.values())
            new = f"{current} {RULE}" if seen_bad and RULE not in current else current + " Be concise."
            return f"```\n{new}\n```"
        step = 12 if role == "judge" else 15                    # the held-out judge has its own scale
        hyps = _BLOCK.findall(user.split("Translation 1:")[1] if "Translation 1:" in user
                              else user.split("English translation:")[1])
        errs = [[{"category": "terminology", "severity": "major", "span": bad,
                  "explanation": f'"{bad}" is not the standard term; use "{std}"'}
                 for std, bad in GLOSS.values() if bad in h] for h in hyps]
        scores = [max(1, 96 - step * len(e)) for e in errs]
        return json.dumps({"score_1": scores[0], "score_2": scores[1]} if len(hyps) == 2
                          else {"errors": errs[0], "score": scores[0]})


# ------------------------------------------------------------------------------------------- the run


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", type=Path, nargs="?", help="run directory with items.jsonl (not needed with --fake)")
    ap.add_argument("--out", type=Path, default=Path("runs/gepa-example"), help="state, caches, ledger, result.json")
    ap.add_argument("--task", default="agy:gemini-3.8-flash-low")
    ap.add_argument("--judge", default=DEFAULT_JUDGE)
    ap.add_argument("--reflection", default="claude-cli:claude-sonnet-5-5")
    ap.add_argument("--heldout-judge", default="agy:claude-opus-5-5-low")
    ap.add_argument("--max-metric-calls", type=int, help="GEPA rollout budget (default 400; 36 with --fake)")
    ap.add_argument("--max-judge-calls", type=int, help="uncached fitness-judge calls allowed in this process")
    ap.add_argument("--minibatch", type=int, default=8, help="reflection minibatch (3 is a coin flip; use 8-16)")
    ap.add_argument("--splits", nargs=3, default=["train", "val", "test"], metavar=("TRAIN", "VAL", "TEST"),
                    help="names in splits.json of the reflection, selection and held-out sets")
    ap.add_argument("--test-limit", type=int, help="only the first N test items in the final comparison (smoke runs)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--fake", action="store_true", help="swap every model for a deterministic stub")
    a = ap.parse_args(argv)

    out, complete = a.out, backends.complete
    if a.fake:
        complete, a.run = FakeModels(), a.run or out / "run"
        a.task, a.judge, a.reflection, a.heldout_judge = "fake:task", "fake:judge", "fake:reflect", "fake:heldout"
        a.minibatch = min(a.minibatch, 3)
        if not (a.run / "items.jsonl").exists():
            fake_run(a.run)
    elif a.run is None:
        ap.error("a run directory is required unless --fake is given")
    if not (a.run / "splits.json").exists():
        harness.make_splits(a.run, seed=a.seed)
    train, val, test = (harness.load_items(a.run, s) for s in a.splits)
    test = test[: a.test_limit]
    log = SimpleNamespace(log=lambda *msg, **kw: print(*msg, file=sys.stderr, flush=True))

    def translate_one(candidate: dict, item: dict) -> str:        # the system under optimization: one model call
        return complete(a.task, candidate["system_prompt"], user_prompt(item)).text.strip()

    def reflect(prompt) -> str:                                    # gepa passes a string, or chat messages
        if not isinstance(prompt, str):
            prompt = "\n\n".join(str(m.get("content", "")) for m in prompt)
        return complete(a.reflection, REFLECT_SYSTEM, prompt).text

    translate = harness.CachedTranslator(translate_one, out / "translations", tag=a.task, jobs=a.jobs)
    ev = Evaluator.from_run(a.run, split=a.splits[:2], judge=a.judge, jobs=a.jobs, max_calls=a.max_judge_calls,
                            ledger=out / "ledger.jsonl", complete=complete)   # cannot score a test item
    gate, seed = PairedAcceptance(ev, train), {"system_prompt": SEED_PROMPT}
    try:
        res = gepa.optimize(
            seed_candidate=seed, trainset=train, valset=val, adapter=MitraGEPAAdapter(translate, ev),
            reflection_lm=reflect, reflection_minibatch_size=a.minibatch, acceptance_criterion=gate,
            max_metric_calls=a.max_metric_calls or (36 if a.fake else 400),
            stop_callbacks=[lambda state: ev.remaining() == 0], run_dir=str(out / "gepa"), cache_evaluation=True,
            seed=a.seed, logger=log)
    except (BudgetExceeded, JudgeUnavailable) as e:                # not a score: stop, fix, rerun to resume
        print(f"stopped: {e}\nrerun with the same --out to resume from {out / 'gepa'}", file=sys.stderr)
        return 1
    best = dict(res.best_candidate)

    # The claim: optimized against seed on held-out works, both orders, under the held-out judge (and under the
    # fitness judge, to see how much of the gain is the fitness judge's own taste).
    ids = [it["id"] for it in test]
    hyp_best, hyp_seed = translate(best, test), translate(seed, test)
    final = {}
    for name, spec in (("heldout_judge", a.heldout_judge), ("fitness_judge", a.judge)):
        tev = Evaluator.from_run(a.run, split=a.splits[2], judge=spec, jobs=a.jobs, ledger=out / "ledger.jsonl",
                                 complete=complete)
        c = tev.compare(ids, hyp_best, hyp_seed)
        log.log(f"test, {name}: {c.summary()}")
        final[name] = {k: v for k, v in asdict(c).items() if k != "per_item"}
    data.write_jsonl(out / "test-outputs.jsonl", [{"id": i, "seed": s, "optimized": b}
                                                  for i, s, b in zip(ids, hyp_seed, hyp_best)])
    u = ev.usage()
    report = {
        "seed": seed, "optimized": best,
        "models": {"task": a.task, "reflection": a.reflection},
        "judges": {"fitness": a.judge, "heldout": a.heldout_judge, "method": ev.method.name,
                   "pair_method": ev.pair_method.name, "prompt": prompts.version()},
        "items": {"train": len(train), "val": len(val), "test": len(test)},
        "val": {"seed": res.val_aggregate_scores[0], "optimized": res.val_aggregate_scores[res.best_idx],
                "candidates": res.num_candidates},
        "test": final,
        "acceptance": [{"n": c.n, "wins": c.wins, "ties": c.ties, "losses": c.losses} for c in gate.history],
        "budget": {"metric_calls": res.total_metric_calls, "judge_calls": u.calls, "judge_cache_hits": u.cache_hits,
                   "judge_input_tokens": u.input_tokens, "judge_output_tokens": u.output_tokens,
                   "translations": translate.misses, "translation_cache_hits": translate.hits,
                   "translation_failures": len(translate.errors)},
    }
    (out / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

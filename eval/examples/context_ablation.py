"""A context ablation with mitra_eval as the referee: one arm per context source, each compared with the baseline.

    uv run python examples/context_ablation.py runs/e12-zh-all --split dev --limit 12 --task claude-cli:claude-haiku-5-5
    uv run python examples/context_ablation.py --fake            # stub models: runs offline in a second

An arm is a function from an item (without its reference) to the prompt the translator sees. Add a glossary,
commentary or parallels arm by writing one more function and listing it in ARMS. Everything else is shared:
translations are registered as systems `<arm>@<task model>` in the run directory (resumable), and each arm is
then tested against `baseline` on the same items by the pairwise judge in both orders. The numbers to report are
the wins / ties / losses and the margin with its interval, per docs/integration.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from mitra_eval import backends, data, harness, prompts
from mitra_eval.api import DEFAULT_JUDGE, Evaluator

SYSTEM = "You translate Classical Chinese Buddhist texts into English. Return only the translation."
ASK = 'Translate this {lang} passage into English.\n\n"""\n{src}\n"""'


def baseline(item: dict) -> str:
    return ASK.format(lang=prompts.LANG.get(item["lang"], item["lang"]), src=item["src"])


def preceding(item: dict) -> str:
    """The baseline plus the source text that precedes the chunk."""
    if not item.get("ctx"):
        return baseline(item)
    return ('Preceding source context (for orientation only; do not translate it):\n"""\n' + item["ctx"]
            + '\n"""\n\n' + baseline(item))


ARMS = {"baseline": baseline, "preceding": preceding}


def fake_complete(spec, system, user, *, sample=0, **kw):
    """Stub models: the translator does better when it was shown context; the judge reads the marker."""
    if spec == "fake:task":
        text = f"translation of {len(user)} chars q={90 if 'Preceding source context' in user else 80}"
    else:
        import re
        q = [int(x) for x in re.findall(r"q=(\d+)", user.split("Translation 1:")[1])]
        text = json.dumps({"score_1": q[0], "score_2": q[1]})
    return SimpleNamespace(text=text, cached=False, input_tokens=0, output_tokens=0, seconds=0.0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", type=Path, nargs="?")
    ap.add_argument("--split", help="a split from splits.json (never the held-out test split while iterating)")
    ap.add_argument("--limit", type=int, help="only the first N items")
    ap.add_argument("--task", default="agy:gemini-3.8-flash-low", help="the translator model")
    ap.add_argument("--judge", default=DEFAULT_JUDGE)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args(argv)

    complete = backends.complete
    if a.fake:
        import tempfile
        complete, a.task, a.judge = fake_complete, "fake:task", "fake:judge"
        a.run = a.run or Path(tempfile.mkdtemp()) / "run"
        if not (a.run / "items.jsonl").exists():
            data.write_jsonl(a.run / "items.jsonl", [
                {"id": f"t{k}", "lang": "zh", "src": f"如是我聞 {k}", "ref": f"Thus have I heard {k}.",
                 "ctx": "一時佛在" if k % 4 else "", "group": f"w{k // 2}"} for k in range(8)])
    elif a.run is None:
        ap.error("a run directory is required unless --fake is given")
    items = harness.load_items(a.run, a.split)[: a.limit]
    ids = [it["id"] for it in items]
    model = a.task.split(":")[-1]

    for arm, prompt_of in ARMS.items():
        new, failed = harness.run_system(
            a.run, f"{arm}@{model}", lambda it, f=prompt_of: complete(a.task, SYSTEM, f(it)).text.strip(),
            ids=ids, jobs=a.jobs)
        print(f"{arm}: {new} new translations, {failed} failed", file=sys.stderr)

    _, systems = data.load_run(a.run)
    ev = Evaluator(a.judge, items=items, jobs=a.jobs, ledger=a.run / "ablation-ledger.jsonl", complete=complete)
    base = systems[f"baseline@{model}"]
    for arm in ARMS:
        if arm == "baseline":
            continue
        cand = systems[f"{arm}@{model}"]
        both = [i for i in ids if i in cand and i in base]
        c = ev.compare(both, [cand[i] for i in both], [base[i] for i in both])
        print(f"{arm} vs baseline: {c.summary()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

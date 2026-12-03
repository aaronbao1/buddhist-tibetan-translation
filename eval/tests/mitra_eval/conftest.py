"""Shared fixtures for the mitra_eval tests. No model calls, no network: every judge call goes to a fake.

This directory deliberately has no __init__.py and every module is named test_meval_*.py, so a sibling
tests/bdrc_eval/ can use whatever basenames it likes without colliding under pytest's default import mode
(an __init__.py here alone would make this directory importable as `mitra_eval` and shadow the real package).
"""

from __future__ import annotations

import json
import re
import threading
from types import SimpleNamespace

import pytest

_PAIR = re.compile(r'Translation 1:\n"""\n(.*?)\n"""\n\nTranslation 2:\n"""\n(.*?)\n"""', re.S)
_ONE = re.compile(r'English translation:\n"""\n(.*?)\n"""', re.S)


class FakeComplete:
    """complete(spec, system, user, *, sample=0) -> object with .text/.cached; records every call."""

    def __init__(self, fn):
        self.fn = fn
        self.calls = []
        self._lock = threading.Lock()

    def __call__(self, spec, system, user, *, sample=0):
        with self._lock:
            self.calls.append(SimpleNamespace(spec=spec, system=system, user=user, sample=sample))
            n = len(self.calls)
        out = self.fn(user, n)
        if isinstance(out, dict):
            out = json.dumps(out)
        return SimpleNamespace(text=out, cached=False) if isinstance(out, str) else out


@pytest.fixture
def fake():
    """fake(fn) or fake("fixed reply") or fake([reply1, reply2, ...]) (the last reply repeats)."""

    def make(spec):
        if callable(spec):
            return FakeComplete(spec)
        if isinstance(spec, list):
            return FakeComplete(lambda user, n: spec[min(n, len(spec)) - 1])
        return FakeComplete(lambda user, n: spec)

    return make


def _q(text: str) -> int:
    return int(re.search(r"q=(\d+)", text).group(1))


@pytest.fixture
def pair_hyps():
    """Pull (hyp1, hyp2) as presented out of a rendered pairwise prompt."""
    return lambda user: _PAIR.search(user).groups()


@pytest.fixture
def quality_judge(fake):
    """A judge that scores each hypothesis by the `q=NN` marker inside it, whatever its position."""

    def fn(user, n):
        m = _PAIR.search(user)
        if m:
            return {"score_1": _q(m.group(1)), "score_2": _q(m.group(2))}
        return {"score": _q(_ONE.search(user).group(1))}

    return fake(fn)


@pytest.fixture
def item():
    return {"id": "i1", "lang": "zh", "src": "如是我聞", "ref": "Thus have I heard."}


def arena_row(item, a, b, first, sa, sb, lang="zh"):
    res = 1.0 if sa > sb else 0.0 if sa < sb else 0.5
    return {"item": item, "lang": lang, "a": a, "b": b, "first": first, "score_a": sa, "score_b": sb, "result": res}


@pytest.fixture
def row():
    return arena_row


@pytest.fixture
def small_run():
    """3 items x systems A/B/C with q= markers; C lacks i3."""
    items = {f"i{k}": {"id": f"i{k}", "lang": "zh", "src": f"src{k}", "ref": f"ref number {k}"} for k in (1, 2, 3)}
    systems = {"A": {i: f"{i} alpha q=90" for i in items}, "B": {i: f"{i} beta q=50" for i in items},
               "C": {i: f"{i} gamma q=20" for i in ("i1", "i2")}}
    return items, systems


@pytest.fixture
def rundir(tmp_path):
    """4 items (2 zh, 2 bo) x systems A/B/C; C lacks zh2. References are all distinct."""
    run = tmp_path / "run"
    ids = [("bo1", "bo"), ("bo2", "bo"), ("zh1", "zh"), ("zh2", "zh")]
    _data.write_jsonl(run / "items.jsonl", [{"id": i, "lang": lg, "src": f"src {i}", "ref": f"reference for {i}"}
                                           for i, lg in ids])
    words = {"A": "the quick brown fox", "B": "a slow green turtle", "C": "some other animal entirely"}
    for s, w in words.items():
        _data.write_jsonl(run / "systems" / f"{s}.jsonl",
                         [{"id": i, "hyp": f"{w} {i}"} for i, _ in ids if not (s == "C" and i == "zh2")])
    return run


from mitra_eval import data as _data  # noqa: E402

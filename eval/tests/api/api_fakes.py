"""Fakes shared by the API tests: a judge that reads `q=NN` markers, and toy items. Imported by name (not via
conftest) because tests/mitra_eval has a conftest of its own."""

from __future__ import annotations

import json
import re
import threading
from types import SimpleNamespace

_PAIR = re.compile(r'Translation 1:\n"""\n(.*?)\n"""\n\nTranslation 2:\n"""\n(.*?)\n"""', re.S)
_ONE = re.compile(r'English translation:\n"""\n(.*?)\n"""', re.S)
REF = "Thus have I heard at one time, number {k}, in the city of Rajagriha."


def q(text: str) -> int:
    return int(re.search(r"q=(\d+)", text).group(1))


class FakeJudge:
    """A `complete` stand-in that scores each hypothesis by its `q=NN` marker.

    errors   {substring of a hypothesis: [mqm errors]} returned by the MQM prompt
    bias     points added to whichever translation is shown first in a pairwise prompt
    reply    fn(user, sample) -> dict | str | None, overriding the default reply when it returns something
    fail     fn(user) -> Exception | None, raised instead of replying
    cache    keep replies in memory, mark repeats `cached`, and answer `is_cached` like backends.is_cached
    """

    def __init__(self, *, errors=None, bias=0, reply=None, fail=None, cache=False):
        self.errors, self.bias, self.reply, self.fail, self.cache = errors or {}, bias, reply, fail, cache
        self.calls, self.store, self._lock = [], {}, threading.Lock()

    def is_cached(self, spec, system, user, sample=0):
        return self.cache and (spec, system, user, sample) in self.store

    def _answer(self, user, sample):
        out = self.reply(user, sample) if self.reply else None
        if out is not None:
            return out
        m = _PAIR.search(user)
        if m:
            return {"score_1": min(100, q(m.group(1)) + self.bias), "score_2": q(m.group(2))}
        hyp = _ONE.search(user).group(1)
        if '"errors"' not in user:
            return {"score": q(hyp)}
        return {"errors": [e for k, es in self.errors.items() if k in hyp for e in es], "score": q(hyp)}

    def __call__(self, spec, system, user, *, sample=0):
        key = (spec, system, user, sample)
        with self._lock:
            hit = self.cache and key in self.store
            if not hit:
                self.calls.append(SimpleNamespace(spec=spec, system=system, user=user, sample=sample))
        if hit:
            return SimpleNamespace(text=self.store[key], cached=True, input_tokens=10, output_tokens=2, seconds=0.5)
        err = self.fail(user) if self.fail else None
        if err is not None:
            raise err
        out = self._answer(user, sample)
        text = out if isinstance(out, str) else json.dumps(out)
        with self._lock:
            self.store[key] = text
        return SimpleNamespace(text=text, cached=False, input_tokens=10, output_tokens=2, seconds=0.5)


def make_items(n: int = 6) -> list[dict]:
    """n items, two per group (work)."""
    return [{"id": f"i{k}", "lang": "zh", "src": f"如是我聞 {k}", "ref": REF.format(k=k), "ctx": f"ctx {k}",
             "group": f"g{k // 2}"} for k in range(n)]


def hyp(k: int, quality: int, tag: str = "alpha") -> str:
    """A hypothesis of plausible length that is not a copy of the reference."""
    return f"So it was that I once heard this, item {k} {tag}, at Rajagriha q={quality}"

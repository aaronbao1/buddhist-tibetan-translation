import pytest

from mitra_eval import select as sel
from mitra_eval.select import chrf, divergence


def test_chrf_identity_is_100():
    s = "Thus have I heard at one time."
    assert chrf(s, s) == pytest.approx(100.0)
    assert chrf("a b", "ab") == pytest.approx(100.0)  # whitespace ignored
    assert chrf("ab", "ab") == pytest.approx(100.0)   # shorter than the n-gram order


def test_chrf_disjoint_is_0():
    assert chrf("aaaa bbbb", "xyz xyz") == 0.0
    assert chrf("abc", "") == 0.0 and chrf("", "abc") == 0.0


def test_chrf_empty_both():
    assert chrf("", "") == 100.0


def test_chrf_range_and_ordering():
    ref = "The Buddha was staying in Rajagriha."
    near, far = "The Buddha was dwelling in Rajagriha.", "A monk asked a question about emptiness."
    assert 0 < chrf(far, ref) < chrf(near, ref) < 100


def test_chrf_symmetric_ish():
    a, b = "The Buddha was staying in Rajagriha.", "The Blessed One dwelt at Rajagriha with monks."
    assert chrf(a, b) == pytest.approx(chrf(b, a), abs=15)
    assert chrf(a, a + "") == chrf(a, a)
    # same-length strings have precision == recall, hence exact symmetry
    assert chrf("abcdefgh", "abcdxfgh") == pytest.approx(chrf("abcdxfgh", "abcdefgh"))


def test_divergence():
    assert divergence(["same text here", "same text here", "same text here"]) == pytest.approx(0.0)
    assert divergence(["only one"]) == 0.0 and divergence([]) == 0.0
    assert divergence(["aaaa", "zzzz"]) == pytest.approx(100.0)
    a, b = "The Buddha was staying in Rajagriha.", "The Blessed One dwelt at Rajagriha with monks."
    assert divergence([a, b]) == pytest.approx(divergence([b, a]))
    assert 0 < divergence([a, b]) < 100


def _run(specs):
    """specs: {id: (lang, ref, hypA, hypB)}"""
    items = {i: {"id": i, "lang": lg, "src": "s", "ref": ref} for i, (lg, ref, _, _) in specs.items()}
    systems = {"A": {i: v[2] for i, v in specs.items() if v[2]}, "B": {i: v[3] for i, v in specs.items() if v[3]}}
    return items, systems


def test_select_orders_by_divergence_and_respects_n():
    items, systems = _run({
        "same": ("zh", "ref one", "identical output", "identical output"),
        "close": ("zh", "ref two", "the quick brown fox jumps", "the quick brown fox leaps"),
        "far": ("zh", "ref three", "the quick brown fox", "an entirely different sentence"),
    })
    got = sel.select(items, systems, 10)
    assert [x["id"] for x in got] == ["far", "close", "same"]
    assert got[-1]["divergence"] == 0.0
    assert all(set(x) == {"id", "lang", "divergence"} for x in got)
    assert [x["id"] for x in sel.select(items, systems, 2)] == ["far", "close"]
    assert sel.select(items, systems, 0) == []


def test_select_drops_duplicate_references():
    items, systems = _run({
        "d1": ("zh", "Thus have I heard.", "aaa", "zzz"),
        "d2": ("zh", "thus have I heard", "bbb", "yyy"),  # same after case/punctuation folding
        "ok": ("zh", "A unique reference", "ccc", "xxx"),
    })
    assert [x["id"] for x in sel.select(items, systems, 10)] == ["ok"]


def test_select_drops_items_missing_a_system():
    items, systems = _run({
        "full": ("zh", "ref one", "aaa", "zzz"),
        "noB": ("zh", "ref two", "bbb", None),
        "emptyA": ("zh", "ref three", "", "yyy"),
    })
    assert [x["id"] for x in sel.select(items, systems, 10)] == ["full"]


def test_select_balances_languages_round_robin():
    specs = {}
    for k in range(5):
        specs[f"zh{k}"] = ("zh", f"zh ref {k}", "aaaa", "zzzz")
    for k in range(2):
        specs[f"bo{k}"] = ("bo", f"bo ref {k}", "aaaa", "zzzz")
    items, systems = _run(specs)
    got = sel.select(items, systems, 4)
    assert [x["lang"] for x in got] == ["bo", "zh", "bo", "zh"]
    got = sel.select(items, systems, 6)
    assert [x["lang"] for x in got] == ["bo", "zh", "bo", "zh", "zh", "zh"]  # bo exhausted, zh fills the rest
    assert len(sel.select(items, systems, 100)) == 7
    assert len({x["id"] for x in got}) == 6


def test_select_deterministic_tie_break_by_id():
    items, systems = _run({k: ("zh", f"ref {k}", "aaaa", "zzzz") for k in ("c", "a", "b")})
    assert [x["id"] for x in sel.select(items, systems, 3)] == ["a", "b", "c"]

"""Harness glue: translation cache, system registration, splits by work, the source-only view. No model calls."""

import json
import threading

import pytest
from api_fakes import make_items

from mitra_eval import data, harness
from mitra_eval.harness import CachedTranslator

CAND = {"system_prompt": "Translate."}


class Translator:
    """fn(candidate, item) -> str that records its calls; fails on the ids in `bad`, returns blank for `blank`."""

    def __init__(self, bad=(), blank=()):
        self.calls, self.bad, self.blank, self._lock = [], set(bad), set(blank), threading.Lock()

    def __call__(self, candidate, item):
        with self._lock:
            self.calls.append((candidate["system_prompt"], item))
        if item["id"] in self.bad:
            raise RuntimeError(f"boom {item['id']}")
        return "" if item["id"] in self.blank else f"{candidate['system_prompt']} -> {item['src']}"


# ------------------------------------------------------------------------------------------- CachedTranslator


def test_cached_translator_translates_once_per_candidate_item_and_tag(tmp_path, items):
    fn = Translator()
    tr = CachedTranslator(fn, tmp_path / "tc", tag="model-a", jobs=3)
    batch = [items[0], items[1], items[0], items[2]]
    out = tr(CAND, batch)
    assert out == [f"Translate. -> {it['src']}" for it in batch] and len(fn.calls) == 3
    assert tr(CAND, batch) == out and len(fn.calls) == 3 and (tr.hits, tr.misses) == (3, 3)
    assert CachedTranslator(fn, tmp_path / "tc", tag="model-a")(dict(CAND), batch) == out and len(fn.calls) == 3
    tr({"system_prompt": "Render."}, batch[:1])
    CachedTranslator(fn, tmp_path / "tc", tag="model-b")(CAND, batch[:1])
    assert len(fn.calls) == 5
    assert tr.one(CAND, items[0]) == out[0] and tr(CAND, []) == []


def test_cached_translator_hides_the_reference_from_the_translator(tmp_path, items):
    fn = Translator()
    CachedTranslator(fn, tmp_path, tag="t")(CAND, items[:2])
    assert all("ref" not in it and it["src"] and it["group"] for _, it in fn.calls)
    assert "ref" in items[0]                                  # the caller's item is untouched


def test_cached_translator_returns_blank_on_failure_and_never_caches_it(tmp_path, items):
    fn = Translator(bad={"i1"}, blank={"i2"})
    tr = CachedTranslator(fn, tmp_path, tag="t", jobs=1)
    out = tr(CAND, items[:3])
    assert out[0] and out[1:] == ["", ""]
    assert [(e["item"], e["error"]) for e in tr.errors] == [("i1", "RuntimeError: boom i1"),
                                                           ("i2", "empty translation")]
    fn.bad, fn.blank = set(), set()
    assert all(tr(CAND, items[:3])) and len(fn.calls) == 5    # i0 from the cache; i1 and i2 retried


# ------------------------------------------------------------------------------------------- systems


def test_register_system_merges_and_refuses_to_change_an_output(rundir):
    harness.register_system(rundir, "new", {"i0": "zero", "i1": "one"})
    harness.register_system(rundir, "new", {"i1": "one", "i2": "two"})
    assert data.load_run(rundir)[1]["new"] == {"i0": "zero", "i1": "one", "i2": "two"}
    with pytest.raises(ValueError, match="i0"):
        harness.register_system(rundir, "new", {"i0": "changed", "i3": "three"})
    assert "i3" not in data.load_run(rundir)[1]["new"]
    harness.register_system(rundir, "new", {"i0": "changed"}, overwrite=True)
    assert data.load_run(rundir)[1]["new"] == {"i0": "changed", "i1": "one", "i2": "two"}
    with pytest.raises(KeyError):
        harness.register_system(rundir, "new", {"nope": "x"})
    with pytest.raises(ValueError):
        harness.register_system(rundir, "a/b", {"i0": "x"})


def test_run_system_translates_missing_ids_only_and_resumes(rundir):
    seen = []

    def tr(item):
        seen.append(item)
        if item["id"] == "i2":
            raise RuntimeError("down")
        return f"hyp {item['id']}"

    harness.register_system(rundir, "sys", {"i0": "kept"})
    assert harness.run_system(rundir, "sys", tr, ids=["i0", "i1", "i2"], jobs=1) == (1, 1)
    assert [it["id"] for it in seen] == ["i1", "i2"] and all("ref" not in it for it in seen)
    assert data.load_run(rundir)[1]["sys"] == {"i0": "kept", "i1": "hyp i1"}
    seen.clear()
    assert harness.run_system(rundir, "sys", lambda it: f"hyp {it['id']}", jobs=4) == (10, 0)
    assert len(data.load_run(rundir)[1]["sys"]) == 12
    assert harness.run_system(rundir, "sys", tr) == (0, 0) and seen == []


# ------------------------------------------------------------------------------------------- splits, source view


def test_make_splits_never_divides_a_work(rundir):
    sp = harness.make_splits(rundir)
    assert json.loads((rundir / "splits.json").read_text()) == sp and list(sp) == ["train", "val", "test"]
    ids = [i for v in sp.values() for i in v]
    assert sorted(ids) == sorted(f"i{k}" for k in range(12)) and all(sp.values())
    group = {it["id"]: it["group"] for it in make_items(12)}
    works = {name: {group[i] for i in v} for name, v in sp.items()}
    assert not (works["train"] & works["val"] or works["train"] & works["test"] or works["val"] & works["test"])
    assert [len(v) for v in sp.values()] == [4, 4, 4]
    assert harness.split_ids(rundir, "val") == sp["val"]
    assert [it["id"] for it in harness.load_items(rundir, ("train", "test"))] == sorted(sp["train"] + sp["test"],
                                                                                      key=ids_order)


def ids_order(i: str) -> int:
    return int(i[1:])


def test_make_splits_is_deterministic_and_guards_the_file(rundir):
    a = harness.make_splits(rundir, seed=1)
    with pytest.raises(FileExistsError):
        harness.make_splits(rundir, seed=2)
    assert harness.make_splits(rundir, seed=1, force=True) == a
    seeds = [json.dumps(harness.make_splits(rundir, seed=s, force=True)) for s in range(6)]
    assert len(set(seeds)) > 1
    sp = harness.make_splits(rundir, fractions={"opt": 0.5, "held": 0.5}, force=True)
    assert [len(v) for v in sp.values()] == [6, 6]


def test_make_splits_falls_back_to_item_ids_without_groups(tmp_path):
    data.write_jsonl(tmp_path / "items.jsonl",
                     [{"id": f"x{k}", "lang": "zh", "src": "s", "ref": "r"} for k in range(10)])
    sp = harness.make_splits(tmp_path)
    assert [len(v) for v in sp.values()] == [3, 3, 4]


def test_source_view_carries_no_reference(rundir, tmp_path):
    out = tmp_path / "view" / "src.jsonl"
    assert harness.source_view(rundir, out) == 12
    rows = data.read_jsonl(out)
    assert all(set(r) == {"id", "lang", "src", "ctx"} for r in rows) and "Rajagriha" not in out.read_text()
    harness.make_splits(rundir)
    assert harness.source_view(rundir, out, split="train") == 4
    assert {r["id"] for r in data.read_jsonl(out)} == set(harness.split_ids(rundir, "train"))


def test_splits_from_field_keeps_an_imported_split(tmp_path):
    from mitra_eval import data, harness
    data.write_jsonl(tmp_path / "items.jsonl", [{"id": "a", "split": "dev"}, {"id": "b", "split": "test"},
                                                {"id": "c", "split": "dev"}])
    assert harness.splits_from_field(tmp_path) == {"dev": ["a", "c"], "test": ["b"]}
    assert [it["id"] for it in harness.load_items(tmp_path, "dev")] == ["a", "c"]
    import pytest
    with pytest.raises(FileExistsError):
        harness.splits_from_field(tmp_path)


def test_context_ablation_example_runs_offline(capsys):
    import importlib.util
    from pathlib import Path
    p = Path(__file__).parents[2] / "examples" / "context_ablation.py"
    spec = importlib.util.spec_from_file_location("context_ablation", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--fake"]) == 0
    out = capsys.readouterr().out
    assert "preceding vs baseline: 6 wins, 2 ties, 0 losses over 8 items" in out   # 2 of 8 items have no context

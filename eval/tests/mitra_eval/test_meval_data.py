import json

import pytest

from mitra_eval import data


def test_write_read_roundtrip(tmp_path):
    rows = [{"id": "a", "hyp": "如是我聞 – “quoted”"}, {"id": "b", "n": 1.5, "nested": {"k": [1, 2]}}]
    p = tmp_path / "deep" / "dir" / "x.jsonl"
    data.write_jsonl(p, rows)
    assert data.read_jsonl(p) == rows
    assert "如是我聞" in p.read_text(encoding="utf-8")  # not ASCII-escaped
    assert [f.name for f in p.parent.iterdir()] == ["x.jsonl"]  # temp file replaced
    data.write_jsonl(p, iter([{"id": "c"}]))  # overwrite, generator input
    assert data.read_jsonl(p) == [{"id": "c"}]


def test_append_jsonl(tmp_path):
    p = tmp_path / "sub" / "a.jsonl"
    data.append_jsonl(p, {"k": 1})
    data.append_jsonl(p, {"k": "二"})
    assert data.read_jsonl(p) == [{"k": 1}, {"k": "二"}]
    assert len(p.read_text(encoding="utf-8").splitlines()) == 2


def test_read_jsonl_skips_blank_lines(tmp_path):
    p = tmp_path / "a.jsonl"
    p.write_text('{"a": 1}\n\n   \n{"a": 2}\n', encoding="utf-8")
    assert data.read_jsonl(p) == [{"a": 1}, {"a": 2}]


def test_load_run(tmp_path):
    items = [{"id": "i1", "lang": "zh", "src": "s1", "ref": "r1"}, {"id": "i2", "lang": "bo", "src": "s2", "ref": "r2"}]
    data.write_jsonl(tmp_path / "items.jsonl", items)
    data.write_jsonl(tmp_path / "systems" / "beta.jsonl", [{"id": "i1", "hyp": "b1"}, {"id": "i2", "hyp": ""}])
    data.write_jsonl(tmp_path / "systems" / "alpha.jsonl", [{"id": "i1", "hyp": "a1"}, {"id": "i2", "hyp": "a2"}])
    (tmp_path / "systems" / "notes.txt").write_text("ignored")
    got_items, systems = data.load_run(tmp_path)
    assert got_items == {"i1": items[0], "i2": items[1]}
    assert list(systems) == ["alpha", "beta"]
    assert systems["alpha"] == {"i1": "a1", "i2": "a2"}
    assert systems["beta"] == {"i1": "b1"}  # empty hypotheses dropped


def test_load_run_without_systems_exits(tmp_path):
    data.write_jsonl(tmp_path / "items.jsonl", [{"id": "i1", "lang": "zh", "src": "s", "ref": "r"}])
    (tmp_path / "systems").mkdir()
    with pytest.raises(SystemExit):
        data.load_run(tmp_path)


def test_judge_dir_slug(tmp_path):
    assert data.judge_dir(tmp_path, "agy:gemini-3.8-flash-low") == tmp_path / "judges" / "agy_gemini-3.8-flash-low"
    assert data.judge_dir(tmp_path, "gemini:models/x:y").name == "gemini_models_x_y"
    assert data.judge_dir(tmp_path, "a:b") != data.judge_dir(tmp_path, "a:c")


# ------------------------------------------------------------------------------------------- MITRA zh TSV

@pytest.fixture
def tsv(tmp_path):
    p = tmp_path / "zh2en_with_ids.tsv"
    lines = ["block_id\tblock_pos\tzh\ten\twork",
             "b1\t1\t一時佛在\tAt one time the Buddha was\tT0001",
             "b1\t0\t如是我聞\tThus have I heard\tT0001",
             "b2\t0\t爾時世尊\tAt that time the World-Honoured One\tT0002"]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def test_import_mitra_zh_sentences(tsv, tmp_path):
    out = tmp_path / "run"
    assert data.import_mitra_zh(tsv, out) == {"items": 3}
    items = data.read_jsonl(out / "items.jsonl")
    assert [it["id"] for it in items] == ["zh:b1:1", "zh:b1:0", "zh:b2:0"]
    assert items[1] == {"id": "zh:b1:0", "lang": "zh", "src": "如是我聞", "ref": "Thus have I heard", "group": "T0001"}
    assert not (out / "systems").exists()


def test_import_mitra_zh_blocks(tsv, tmp_path):
    out = tmp_path / "run"
    assert data.import_mitra_zh(tsv, out, block=True) == {"items": 2}
    items = {it["id"]: it for it in data.read_jsonl(out / "items.jsonl")}
    assert set(items) == {"zh:b1", "zh:b2"}
    assert items["zh:b1"]["src"] == "如是我聞\n一時佛在"  # ordered by block_pos, not file order
    assert items["zh:b1"]["ref"] == "Thus have I heard\nAt one time the Buddha was"
    assert items["zh:b1"]["group"] == "T0001" and items["zh:b1"]["lang"] == "zh"
    assert items["zh:b2"]["src"] == "爾時世尊"


def test_import_mitra_zh_sentence_ids_without_block_pos(tmp_path):
    p = tmp_path / "t.tsv"
    p.write_text("block_id\tzh\ten\nb1\t甲\tA\nb1\t乙\tB\n", encoding="utf-8")
    data.import_mitra_zh(p, tmp_path / "run")
    items = data.read_jsonl(tmp_path / "run" / "items.jsonl")
    assert [it["id"] for it in items] == ["zh:b1:0", "zh:b1:1"]  # falls back to the row index
    assert items[0]["group"] == ""


# ------------------------------------------------------------------------------------------- E12

@pytest.fixture
def cw(tmp_path):
    root = tmp_path / "chinese-workflow"
    proc = root / "data" / "processed" / "e12"
    proc.mkdir(parents=True)
    items = [
        {"id": "t1", "lang": "zh", "split": "test", "src": ["甲", "乙"], "ref": ["A", "B"],
         "ctx_prev_src": ["前", "文"], "work": "T0001"},
        {"id": "t2", "lang": "zh", "split": "test", "src": ["丙"], "ref": ["C"], "group": "G2"},
        {"id": "d1", "lang": "zh", "split": "dev", "src": ["丁"], "ref": ["D"], "work": "T0003"},
    ]
    (proc / "zh.json").write_text(json.dumps({"items": items}, ensure_ascii=False), encoding="utf-8")
    runs = root / "translation" / "experiments" / "E12-chunk-translation" / "runs"

    def arm(name, rows, fname="zh-test.jsonl"):
        data.write_jsonl(runs / name / fname, rows)

    arm("plain@flash", [{"id": "t1", "translation": "A B"}, {"id": "t2", "translation": "C"},
                        {"id": "d1", "translation": "dev row, wrong split"}])
    arm("kepan@opus", [{"id": "t1", "translation": "A and B"}, {"id": "t2", "translation": ""}])
    arm("_scratch@flash", [{"id": "t1", "translation": "x"}])       # leading underscore: skipped
    arm("no-at-sign", [{"id": "t1", "translation": "x"}])            # not arm@model: skipped
    arm("devonly@flash", [{"id": "d1", "translation": "x"}], "zh-dev.jsonl")  # no file for this split
    arm("other@flash", [{"id": "zzz", "translation": "x"}])          # no matching ids: no system file
    (runs / "README@x.md").write_text("a stray file")
    return root


def test_import_e12(cw, tmp_path):
    out = tmp_path / "run"
    res = data.import_e12(cw, out, lang="zh", split="test")
    assert res == {"items": 2, "systems": {"kepan@opus": 1, "plain@flash": 2}}
    items, systems = data.load_run(out)
    assert items["t1"] == {"id": "t1", "lang": "zh", "src": "甲\n乙", "ref": "A\nB", "ctx": "前\n文", "group": "T0001",
                           "split": "test"}
    assert items["t2"]["ctx"] == "" and items["t2"]["group"] == "G2"
    assert set(items) == {"t1", "t2"}
    assert systems == {"kepan@opus": {"t1": "A and B"}, "plain@flash": {"t1": "A B", "t2": "C"}}
    assert sorted(p.name for p in (out / "systems").iterdir()) == ["kepan@opus.jsonl", "plain@flash.jsonl"]


def test_import_e12_split_and_arms(cw, tmp_path):
    res = data.import_e12(cw, tmp_path / "dev", lang="zh", split="dev")
    assert res == {"items": 1, "systems": {"devonly@flash": 1}}
    res = data.import_e12(cw, tmp_path / "one", lang="zh", split="test", arms=["plain@flash"])
    assert res["systems"] == {"plain@flash": 2}
    assert [p.name for p in (tmp_path / "one" / "systems").iterdir()] == ["plain@flash.jsonl"]

import json

import pytest

from mitra_eval import cli, data

JUDGE = "fake:j"


def _out(capsys):
    return capsys.readouterr().out.strip()


def test_select(rundir, capsys):
    assert cli.main(["select", str(rundir), "-n", "2"]) == 0
    assert "selected 2 items" in _out(capsys)
    sel = json.loads((rundir / "selected.json").read_text())
    assert sel["n"] == 2 and sel["systems"] == ["A", "B", "C"]
    assert [x["lang"] for x in sel["items"]] == ["bo", "zh"]
    assert "zh2" not in {x["id"] for x in sel["items"]}  # C has no hypothesis for it


def test_select_more_than_available(rundir, capsys):
    assert cli.main(["select", str(rundir)]) == 0
    assert "selected 3 items" in _out(capsys)


def test_score_dry_run(rundir, capsys):
    assert cli.main(["score", str(rundir), "--judge", JUDGE, "--dry-run"]) == 0
    assert _out(capsys) == "11 calls"
    assert cli.main(["score", str(rundir), "--judge", JUDGE, "--dry-run", "--mqm", "--systems", "A", "C"]) == 0
    assert _out(capsys) == "7 calls"
    assert cli.main(["score", str(rundir), "--judge", JUDGE, "--dry-run", "--limit", "1"]) == 0
    assert _out(capsys) == "3 calls"
    assert not (rundir / "judges").exists()  # a dry run writes nothing


def test_arena_dry_run(rundir, capsys):
    assert cli.main(["arena", str(rundir), "--judge", JUDGE, "--dry-run"]) == 0
    assert _out(capsys) == "20 calls"  # 3 items x 3 pairs x 2 orders + 1 item x 1 pair x 2 orders
    assert cli.main(["arena", str(rundir), "--judge", JUDGE, "--dry-run", "--orders", "random"]) == 0
    assert _out(capsys) == "10 calls"
    assert cli.main(["arena", str(rundir), "--judge", JUDGE, "--dry-run", "--systems", "A", "B"]) == 0
    assert _out(capsys) == "8 calls"
    assert cli.main(["arena", str(rundir), "--judge", JUDGE, "--dry-run", "--limit", "2"]) == 0
    assert _out(capsys) == "12 calls"
    assert not (rundir / "judges").exists()


def test_selected_flag(rundir, capsys):
    with pytest.raises(SystemExit, match="selected.json missing"):
        cli.main(["arena", str(rundir), "--judge", JUDGE, "--dry-run", "--selected"])
    cli.main(["select", str(rundir), "-n", "2"])
    capsys.readouterr()
    assert cli.main(["arena", str(rundir), "--judge", JUDGE, "--dry-run", "--selected"]) == 0
    assert _out(capsys) == "12 calls"
    assert cli.main(["score", str(rundir), "--judge", JUDGE, "--dry-run", "--selected"]) == 0
    assert _out(capsys) == "6 calls"


def test_unknown_system_exits(rundir):
    with pytest.raises(SystemExit, match="unknown systems"):
        cli.main(["score", str(rundir), "--judge", JUDGE, "--dry-run", "--systems", "A", "Z"])


def test_missing_subcommand_exits():
    with pytest.raises(SystemExit):
        cli.main([])


def _arena_rows(row, langs=("zh",)):
    rows = []
    for lg in langs:
        for k in range(4):
            iid = f"{lg}{k}"
            for first in ("A", "B"):
                rows.append(row(iid, "A", "B", first, 90, 40, lg))
            for first in ("A", "C"):
                rows.append(row(iid, "A", "C", first, 90, 20, lg))
            for first in ("B", "C"):
                rows.append(row(iid, "B", "C", first, 60 if k else 30, 30, lg))  # one tie pair
    return rows


def test_elo(rundir, row, capsys):
    jd = data.judge_dir(rundir, JUDGE)
    data.write_jsonl(jd / "arena.jsonl", _arena_rows(row))
    assert cli.main(["elo", str(rundir), "--judge", JUDGE, "--boots", "20"]) == 0
    out = _out(capsys)
    assert out.startswith(f"# Arena Elo, judge {JUDGE}")
    assert "24 comparisons over 4 items" in out
    lines = [ln for ln in out.splitlines() if ln.startswith("| ") and "system" not in ln]
    assert [ln.split("|")[2].strip() for ln in lines] == ["A", "B", "C"]
    assert [ln.split("|")[1].strip() for ln in lines] == ["1", "2", "3"]
    assert "## " not in out  # single language: no per-language tables
    lb = json.loads((jd / "leaderboard.json").read_text())
    assert [r["system"] for r in lb["board"]] == ["A", "B", "C"]
    assert lb["comparisons"] == 24 and lb["order_consistency"] == 1.0 and lb["per_lang"] == {}
    assert lb["tie_rate"] == pytest.approx(2 / 24, abs=1e-4)
    assert (jd / "leaderboard.md").read_text().strip() == out


def test_elo_systems_filter_and_per_lang(rundir, row, capsys):
    jd = data.judge_dir(rundir, JUDGE)
    data.write_jsonl(jd / "arena.jsonl", _arena_rows(row, langs=("bo", "zh")))
    assert cli.main(["elo", str(rundir), "--judge", JUDGE, "--boots", "10", "--systems", "A", "B"]) == 0
    out = _out(capsys)
    assert "## bo" in out and "## zh" in out
    lb = json.loads((jd / "leaderboard.json").read_text())
    assert [r["system"] for r in lb["board"]] == ["A", "B"]
    assert set(lb["per_lang"]) == {"bo", "zh"}




def test_elo_boots_zero_single_language(rundir, row, capsys):
    jd = data.judge_dir(rundir, JUDGE)
    data.write_jsonl(jd / "arena.jsonl", _arena_rows(row))
    assert cli.main(["elo", str(rundir), "--judge", JUDGE, "--boots", "0"]) == 0
    assert "| – |" in _out(capsys)


def test_agree(rundir, row, capsys):
    for j in ("fake:one", "fake:two"):
        data.write_jsonl(data.judge_dir(rundir, j) / "arena.jsonl", _arena_rows(row))
    assert cli.main(["agree", str(rundir), "--judges", "fake:one", "fake:two"]) == 0
    ag = json.loads(_out(capsys))
    assert ag["verdict_agreement"] == 1.0 and ag["elo_spearman"] == 1.0 and ag["judges"] == ["fake:one", "fake:two"]
    assert json.loads((rundir / "agreement.json").read_text()) == ag


def test_import_commands(tmp_path, capsys):
    tsv = tmp_path / "t.tsv"
    tsv.write_text("block_id\tblock_pos\tzh\ten\nb1\t0\t甲\tA\nb1\t1\t乙\tB\n", encoding="utf-8")
    assert cli.main(["import-mitra-zh", str(tmp_path / "s"), "--tsv", str(tsv)]) == 0
    assert json.loads(_out(capsys)) == {"items": 2}
    assert cli.main(["import-mitra-zh", str(tmp_path / "b"), "--tsv", str(tsv), "--block"]) == 0
    assert json.loads(_out(capsys)) == {"items": 1}

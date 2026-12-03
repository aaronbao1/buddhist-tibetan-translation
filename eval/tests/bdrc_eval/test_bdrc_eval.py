"""Tests for the BDRC judge port. No model calls: every judgment goes to a fake `complete`."""

from __future__ import annotations

import ast
import hashlib
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from bdrc_eval import cli, judge, prompts, run
from mitra_eval import data

ITEM_BO = {"id": "bo:1", "lang": "bo", "src": "བཅོམ་ལྡན་འདས།", "ref": "The Blessed One."}
ITEM_ZH = {"id": "zh:1", "lang": "zh", "src": "如是我聞", "ref": "Thus have I heard.", "ctx": "PRECEDING"}


def good(**over) -> dict:
    d = {"score_overall": 80, "semantic_adequacy_score": 81, "terminology_score": 82,
         "doctrinal_precision_score": 83, "style_register_score": 84, "critical_failure": False,
         "omission_flag": False, "addition_flag": False, "error_tags": [], "mqm_errors": [],
         "rationale": "fine", "rationale_code": "NO_MATERIAL_ERRORS"}
    d.update(over)
    return d


def err(**over) -> dict:
    e = {"category": "accuracy", "severity": "major", "span": "x", "description": "wrong",
         "rationale_code": "PROVIDER_REPORTED_MQM_FINDING"}
    e.update(over)
    return e


class Fake:
    def __init__(self, replies):
        self.replies, self.calls, self.lock = replies, [], threading.Lock()

    def __call__(self, spec, system, user, *, sample=0):
        with self.lock:
            self.calls.append(SimpleNamespace(spec=spec, system=system, user=user, sample=sample))
            n = len(self.calls)
        r = self.replies(user, n) if callable(self.replies) else self.replies[min(n, len(self.replies)) - 1]
        return SimpleNamespace(text=r if isinstance(r, str) else json.dumps(r), cached=False)


# ------------------------------------------------------------------------------------------------ prompts


def test_prompt_text_is_pinned():
    for name in ("SYSTEM_PROMPT", "PROMPT_TEMPLATE"):
        assert hashlib.sha256(getattr(prompts, name).encode()).hexdigest() == prompts.SHA256[name]
    assert prompts.SHA256["SYSTEM_PROMPT"].startswith("cb6df92f")
    assert prompts.SHA256["PROMPT_TEMPLATE"].startswith("3c06cd05")


def test_prompt_matches_local_clone_if_present():
    src = (Path(__file__).resolve().parents[3] / "chinese-workflow/data/raw/forgues-bench-v1/scripts/"
           "benchmark_scale_openrouter_judge_runner.py")
    if not src.exists():
        pytest.skip("pinned clone of Forgues's repository not present")
    found = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(src.read_text()).body
             if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("SYSTEM_PROMPT", "PROMPT_TEMPLATE")}
    assert found == {"SYSTEM_PROMPT": prompts.SYSTEM_PROMPT, "PROMPT_TEMPLATE": prompts.PROMPT_TEMPLATE}


def test_tibetan_is_unchanged():
    assert prompts.system("bo") == prompts.SYSTEM_PROMPT
    assert prompts.template("bo") == prompts.PROMPT_TEMPLATE


def test_chinese_changes_only_the_language_name():
    assert "Classical Chinese to English" in prompts.system("zh")
    t = prompts.template("zh")
    assert "Tibetan" not in t and "Classical Chinese Buddhist source passage" in t
    assert "fidelity to the Chinese source meaning" in t
    assert t.replace("Chinese", "Tibetan") == prompts.PROMPT_TEMPLATE


def test_unknown_language_rejected():
    with pytest.raises(ValueError):
        prompts.system("xx")


def test_render_layout_matches_his_render_prompt():
    user = prompts.render(ITEM_BO, "sysA", "HYP")
    blocks = user.split("\n\n")
    assert user.startswith(prompts.PROMPT_TEMPLATE.strip())
    meta = json.loads(blocks[-4].removeprefix("Candidate metadata:\n"))
    assert meta == {"benchmark_scope_id": "mitra-eval", "candidate_id": "sysA::bo:1", "passage_id": "bo:1",
                    "system_id": "sysA"}
    assert list(meta) == sorted(meta)
    assert blocks[-3:] == ["Source text:\n" + ITEM_BO["src"], "Candidate translation:\nHYP", "Return JSON only."]


def test_render_never_shows_reference_or_context():
    user = prompts.render(ITEM_ZH, "sysA", "HYP")
    assert ITEM_ZH["ref"] not in user and "PRECEDING" not in user


def test_blind_drops_metadata():
    user = prompts.render(ITEM_BO, "sysA", "HYP", blind=True)
    assert "sysA" not in user and "Candidate metadata" not in user
    assert user != prompts.render(ITEM_BO, "sysA", "HYP")


def test_render_rejects_empty_source():
    with pytest.raises(ValueError):
        prompts.render({"id": "x", "lang": "bo", "src": "  "}, "s", "h")


# ------------------------------------------------------------------------------------------------ parsing


def test_parse_strict_and_fenced():
    assert judge.parse('{"a": 1}', mode="strict") == {"a": 1}
    assert judge.parse('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(judge.JudgeValidationError):
        judge.parse('```json\n{"a": 1}\n```', mode="strict")


@pytest.mark.parametrize("text", ['Here you go: {"a": 1}', "[1]", "", "not json"])
def test_parse_rejects(text):
    with pytest.raises(judge.JudgeValidationError):
        judge.parse(text)


def test_parse_unknown_mode():
    with pytest.raises(judge.JudgeValidationError):
        judge.parse("{}", mode="loose")


def test_normalize_accepts_good_payload():
    out = judge.normalize(good(mqm_errors=[err()], error_tags=[" a ", "a", "b"], critical_failure_reason="n/a"))
    assert out["score_overall"] == 80.0 and out["error_tags"] == ["a", "b"]
    assert out["mqm_errors"][0]["category"] == "accuracy" and "critical_failure_reason" not in out


@pytest.mark.parametrize("payload, code", [
    ({k: v for k, v in good().items() if k != "rationale"}, "judge_payload_missing"),
    (good(extra=1), "judge_payload_extra_keys"),
    (good(score_overall=101), "invalid_score:score_overall"),
    (good(score_overall=-1), "invalid_score:score_overall"),
    (good(terminology_score="80"), "invalid_score:terminology_score"),
    (good(style_register_score=True), "invalid_score:style_register_score"),
    (good(omission_flag="false"), "invalid_bool:omission_flag"),
    (good(error_tags="x"), "error_tags_not_string_list"),
    (good(error_tags=[""]), "error_tags_not_string_list"),
    (good(mqm_errors={}), "mqm_errors_not_list"),
    (good(mqm_errors=["x"]), "mqm_error_1_not_object"),
    (good(mqm_errors=[err(category="Accuracy")]), "mqm_error_1_invalid_category"),
    (good(mqm_errors=[err(severity="severe")]), "mqm_error_1_invalid_severity"),
    (good(mqm_errors=[err(description="")]), "mqm_error_1_missing_description"),
    (good(mqm_errors=[err(rationale_code="X")]), "mqm_error_1_invalid_rationale_code"),
    (good(rationale=" "), "missing_rationale"),
    (good(rationale_code="OK"), "invalid_rationale_code"),
])
def test_normalize_fails_closed(payload, code):
    with pytest.raises(judge.JudgeValidationError, match=code):
        judge.normalize(payload)


def test_scores_are_not_clamped():
    assert judge.normalize(good(score_overall=0))["score_overall"] == 0.0
    assert judge.normalize(good(score_overall=100))["score_overall"] == 100.0


# ------------------------------------------------------------------------------------------------ judge_one


def test_judge_one_success_records_hash_and_system_prompt():
    f = Fake([good()])
    row = judge.judge_one(ITEM_ZH, "sysA", "HYP", "fake:m", complete=f)
    assert row["score_overall"] == 80.0 and row["retry_count"] == 0
    assert row["prompt_hash"] == hashlib.sha256(f.calls[0].user.encode()).hexdigest()
    assert f.calls[0].system == prompts.system("zh")


def test_judge_one_retries_same_prompt_then_succeeds():
    f = Fake(["garbage", good(score_overall=150), good()])
    row = judge.judge_one(ITEM_BO, "sysA", "HYP", "fake:m", complete=f)
    assert row["retry_count"] == 2 and len(f.calls) == 3
    assert len({c.user for c in f.calls}) == 1 and len({c.sample for c in f.calls}) == 3


def test_judge_one_gives_up_after_three_attempts():
    f = Fake(["garbage"])
    with pytest.raises(judge.JudgeValidationError, match="after 3 attempts"):
        judge.judge_one(ITEM_BO, "sysA", "HYP", "fake:m", complete=f)
    assert len(f.calls) == 3


# ------------------------------------------------------------------------------------------------ runner


@pytest.fixture
def rundir(tmp_path):
    items = [{"id": f"zh:{i}", "lang": "zh", "src": f"源{i}", "ref": f"ref{i}"} for i in range(4)]
    data.write_jsonl(tmp_path / "items.jsonl", items)
    data.write_jsonl(tmp_path / "systems/A.jsonl", [{"id": it["id"], "hyp": f"A-{it['id']}"} for it in items])
    data.write_jsonl(tmp_path / "systems/B.jsonl", [{"id": it["id"], "hyp": f"B-{it['id']}"} for it in items[:3]])
    return tmp_path


def by_system(user, n):
    return good(score_overall=90 if "Candidate translation:\nA-" in user else 60)


def test_plan_skips_missing_hypotheses(rundir):
    items, systems = data.load_run(rundir)
    assert len(run.plan(items, systems, sorted(items))) == 7
    assert len(run.plan(items, systems, sorted(items)[:2])) == 4


def test_run_writes_rows_and_resumes(rundir):
    items, systems = data.load_run(rundir)
    out = rundir / "judges/fake_m/bdrc.jsonl"
    f = Fake(by_system)
    assert run.run(items, systems, sorted(items), "fake:m", out, complete=f) == (7, 0)
    rows = data.read_jsonl(out)
    assert {(r["item"], r["system"]) for r in rows} == set(run.plan(items, systems, sorted(items)))
    assert all(r["prompt_template_id"] == prompts.PROMPT_TEMPLATE_ID and r["blind"] is False for r in rows)
    assert run.run(items, systems, sorted(items), "fake:m", out, complete=f) == (0, 0)
    assert len(f.calls) == 7
    assert run.run(items, systems, sorted(items), "fake:m", out, blind=True, complete=f) == (7, 0)


def test_failed_judgment_leaves_no_row(rundir):
    items, systems = data.load_run(rundir)
    out = rundir / "judges/fake_m/bdrc.jsonl"
    f = Fake(lambda user, n: "garbage" if "A-zh:0" in user else good())
    assert run.run(items, systems, sorted(items), "fake:m", out, jobs=1, complete=f) == (6, 1)
    assert ("zh:0", "A") not in {(r["item"], r["system"]) for r in data.read_jsonl(out)}


def _row(item, system, judge_id, score, **over):
    return {"item": item, "system": system, "judge": judge_id, **judge.normalize(good(score_overall=score, **over))}


def test_report_v1_is_pooled_and_v11_averages_judges_per_passage():
    rows = [_row("i1", "A", "j1", 100), _row("i1", "A", "j2", 80), _row("i2", "A", "j1", 40),
            _row("i1", "B", "j1", 50), _row("i2", "B", "j1", 50)]
    v1 = {r["system"]: r for r in run.report(rows, method="v1")}
    v11 = {r["system"]: r for r in run.report(rows, method="v1.1")}
    assert v1["A"]["score"] == pytest.approx(73.33) and v1["A"]["ci_lo"] is None
    assert v11["A"]["score"] == 65.0 and v11["A"]["n_items"] == 2 and v11["A"]["judges"] == ["j1", "j2"]
    assert v11["A"]["ci_lo"] <= 65.0 <= v11["A"]["ci_hi"]
    assert v11["B"]["ci_lo"] == v11["B"]["ci_hi"] == 50.0
    assert [r["system"] for r in run.report(rows)] == ["A", "B"] and run.report(rows)[0]["rank"] == 1
    assert run.report(rows) == run.report(rows)


def test_report_rates_and_unknown_method():
    rows = [_row("i1", "A", "j", 10, critical_failure=True, mqm_errors=[err(), err()]), _row("i2", "A", "j", 90)]
    r = run.report(rows)[0]
    assert r["critical_failure_rate"] == 0.5 and r["mqm_errors_per_row"] == 1.0
    with pytest.raises(ValueError):
        run.report(rows, method="v2")


# ------------------------------------------------------------------------------------------------ cli


def test_cli_dry_run_and_report(rundir, capsys, monkeypatch):
    assert cli.main(["judge", str(rundir), "--limit", "2", "--dry-run"]) == 0
    assert capsys.readouterr().out.strip() == "4 calls"
    monkeypatch.setattr(judge, "_complete", Fake(by_system))
    monkeypatch.setattr(judge.judge_one, "__kwdefaults__", {**judge.judge_one.__kwdefaults__,
                                                             "complete": judge._complete})
    assert cli.main(["judge", str(rundir), "--judge", "fake:m"]) == 0
    assert cli.main(["report", str(rundir), "--judges", "fake:m"]) == 0
    out = capsys.readouterr().out
    assert out.index("| A |") < out.index("| B |")
    rep = json.loads((rundir / "judges/fake_m/bdrc-report.json").read_text())
    assert rep["table"][0]["system"] == "A" and rep["table"][0]["score"] == 90.0


def test_cli_report_without_rows_exits(rundir):
    with pytest.raises(SystemExit):
        cli.main(["report", str(rundir), "--judges", "nobody:x"])


def test_package_imports_only_allowed_mitra_eval_modules():
    allowed = {"mitra_eval.backends", "mitra_eval.data"}
    for f in Path(prompts.__file__).parent.glob("*.py"):
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("mitra_eval"):
                names = {f"{n.module}.{a.name}" for a in n.names} if n.module == "mitra_eval" else {n.module}
                assert names <= allowed, (f.name, names)
            if isinstance(n, ast.Import):
                assert all(not a.name.startswith("mitra_eval") or a.name in allowed for a in n.names), f.name

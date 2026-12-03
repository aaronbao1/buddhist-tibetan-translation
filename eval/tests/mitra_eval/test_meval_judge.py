import json
from types import SimpleNamespace

import pytest

from mitra_eval import judge
from mitra_eval.judge import JudgeError, extract_json

SPEC = "fake:judge"


# ------------------------------------------------------------------------------------------- extract_json

@pytest.mark.parametrize("text, want", [
    ('{"score": 5}', {"score": 5}),
    ('```json\n{"score": 5}\n```', {"score": 5}),
    ('```\n{"score": 5}\n```', {"score": 5}),
    ('Sure! Here it is: {"score": 5} Hope that helps.', {"score": 5}),
    ('{"errors": [{"category": "x", "meta": {"a": {"b": 1}}}], "score": 3}',
     {"errors": [{"category": "x", "meta": {"a": {"b": 1}}}], "score": 3}),
    ('I think {this is not json} but {"score": 7} is', {"score": 7}),
    ('{"score": 1} and later {"score": 2}', {"score": 1}),
])
def test_extract_json(text, want):
    assert extract_json(text) == want


@pytest.mark.parametrize("text", ["no json here", "", None, "[1, 2, 3]", "{broken", '"score": 5'])
def test_extract_json_none_raises(text):
    with pytest.raises(JudgeError):
        extract_json(text)


def test_judge_error_is_value_error():
    assert issubclass(JudgeError, ValueError)


# ------------------------------------------------------------------------------------------- absolute

@pytest.mark.parametrize("raw, want", [(1, 1.0), (100, 100.0), (85, 85.0), (85.5, 85.5), (0, 1.0), (0.4, 1.0)])
def test_score_accepted_and_zero_clamped(item, fake, raw, want):
    v = judge.absolute(item, "hyp", SPEC, complete=fake({"score": raw}))
    assert v["score"] == want and isinstance(v["score"], float)


@pytest.mark.parametrize("raw", [True, False, 101, 100.5, -1, "85", None, [85]])
def test_score_rejected(item, fake, raw):
    c = fake({"score": raw})
    with pytest.raises(JudgeError):
        judge.absolute(item, "hyp", SPEC, complete=c)
    assert len(c.calls) == 3


def test_missing_score_key(item, fake):
    with pytest.raises(JudgeError):
        judge.absolute(item, "hyp", SPEC, complete=fake({"rating": 50}))


def test_retry_then_success(item, fake):
    c = fake(["I cannot answer", '{"score": true}', '```json\n{"score": 70}\n```'])
    assert judge.absolute(item, "hyp", SPEC, complete=c)["score"] == 70.0
    assert [x.sample for x in c.calls] == [0, 1000, 2000]  # each retry is a fresh sample, so not a cache hit
    assert all(x.spec == SPEC for x in c.calls)


def test_retry_sample_offsets_from_base_sample(item, fake):
    c = fake(["bad", {"score": 3}])
    judge.absolute(item, "hyp", SPEC, sample=7, complete=c)
    assert [x.sample for x in c.calls] == [7, 1007]


def test_failure_after_retries(item, fake):
    c = fake("never json")
    with pytest.raises(JudgeError, match="fake:judge.*2 tries"):
        judge.absolute(item, "hyp", SPEC, retries=2, complete=c)
    assert len(c.calls) == 2


def test_no_retry_when_first_reply_valid(item, fake):
    c = fake({"score": 50})
    judge.absolute(item, "hyp", SPEC, complete=c)
    assert len(c.calls) == 1


def test_cached_flag_passthrough(item):
    hit = lambda *a, **k: SimpleNamespace(text='{"score": 9}', cached=True)  # noqa: E731
    bare = lambda *a, **k: SimpleNamespace(text='{"score": 9}')  # noqa: E731
    assert judge.absolute(item, "h", SPEC, complete=hit)["cached"] is True
    assert judge.absolute(item, "h", SPEC, complete=bare)["cached"] is False


def test_absolute_sends_system_and_normalised_hyp(item, fake):
    c = fake({"score": 50})
    judge.absolute(item, "  line one  \n\t line two \n\n", SPEC, complete=c)
    call = c.calls[0]
    assert "Classical Chinese" in call.system
    assert '"""\nline one\nline two\n"""' in call.user
    assert item["src"] in call.user and item["ref"] in call.user


def test_norm():
    assert judge.norm("  a \n  b  \n") == "a\nb"
    assert judge.norm(None) == "" and judge.norm("") == ""


# ------------------------------------------------------------------------------------------- MQM

def _err(sev="minor", span="", cat="fluency", **kw):
    return {"category": cat, "severity": sev, "span": span, "explanation": "why", **kw}


def test_mqm_weights_constant():
    assert judge.WEIGHTS == {"minor": 1, "major": 5, "critical": 25}


def test_mqm_parsing_and_penalty(item, fake):
    reply = {"errors": [_err("minor"), _err("major"), _err("critical"), _err("MAJOR")], "score": 40}
    c = fake(reply)
    v = judge.absolute(item, "some hyp", SPEC, mqm=True, complete=c)
    assert v["score"] == 40.0
    assert v["mqm_penalty"] == 1 + 5 + 25 + 5
    assert [e["severity"] for e in v["errors"]] == ["minor", "major", "critical", "major"]
    assert set(v["errors"][0]) == {"category", "severity", "span", "explanation", "span_found"}
    assert "MQM" in c.calls[0].user


@pytest.mark.parametrize("sev, pen", [("minor", 1), ("major", 5), ("critical", 25)])
def test_mqm_single_penalty(item, fake, sev, pen):
    v = judge.absolute(item, "h", SPEC, mqm=True, complete=fake({"errors": [_err(sev)], "score": 50}))
    assert v["mqm_penalty"] == pen


def test_mqm_no_errors(item, fake):
    v = judge.absolute(item, "h", SPEC, mqm=True, complete=fake({"errors": [], "score": 99}))
    assert v["errors"] == [] and v["mqm_penalty"] == 0


def test_mqm_span_found_logic(fake):
    item = {"id": "i", "lang": "zh", "src": "如是我聞一時", "ref": "Thus have I heard."}
    errs = [
        _err(span="I heard", cat="accuracy/mistranslation"),   # in hyp
        _err(span="not present", cat="accuracy/mistranslation"),  # nowhere
        _err(span="一時", cat="accuracy/omission"),              # omission: found in source
        _err(span="一時", cat="accuracy/mistranslation"),        # in source but not an omission
        _err(span="", cat="fluency"),                           # empty span never counts
        _err(span="Thus", cat="accuracy/omission"),             # omission category, but span is in hyp
    ]
    v = judge.absolute(item, "  Thus have I heard  ", SPEC, mqm=True, complete=fake({"errors": errs, "score": 60}))
    assert [e["span_found"] for e in v["errors"]] == [True, False, True, False, False, True]


@pytest.mark.parametrize("reply", [
    {"errors": [_err("catastrophic")], "score": 50},
    {"errors": [{"category": "fluency", "span": "x"}], "score": 50},  # severity missing
    {"errors": ["not an object"], "score": 50},
    {"errors": "none", "score": 50},
    {"score": 50},
])
def test_mqm_invalid_rejected(item, fake, reply):
    c = fake(reply)
    with pytest.raises(JudgeError):
        judge.absolute(item, "h", SPEC, mqm=True, complete=c)
    assert len(c.calls) == 3


def test_plain_mode_ignores_errors_key(item, fake):
    v = judge.absolute(item, "h", SPEC, complete=fake({"errors": [_err("bogus")], "score": 50}))
    assert set(v) == {"score", "cached"}


# ------------------------------------------------------------------------------------------- pairwise

def test_pairwise_score_1_is_first_presented(item, fake, pair_hyps):
    def fn(user, n):
        h1, h2 = pair_hyps(user)
        return {"score_1": len(h1), "score_2": len(h2)}

    c = fake(fn)
    v = judge.pairwise(item, "four", "sixsix", SPEC, complete=c)
    assert (v["score_1"], v["score_2"]) == (4.0, 6.0)
    v = judge.pairwise(item, "sixsix", "four", SPEC, complete=c)
    assert (v["score_1"], v["score_2"]) == (6.0, 4.0)
    assert pair_hyps(c.calls[0].user) == ("four", "sixsix")
    assert pair_hyps(c.calls[1].user) == ("sixsix", "four")


def test_pairwise_normalises_and_reports_cached(item, fake, pair_hyps):
    c = fake({"score_1": 0, "score_2": 100})
    v = judge.pairwise(item, "  a  \n b ", "\nc\n", SPEC, complete=c)
    assert v == {"score_1": 1.0, "score_2": 100.0, "cached": False}
    assert pair_hyps(c.calls[0].user) == ("a\nb", "c")


@pytest.mark.parametrize("reply", [{"score_1": 50}, {"score_1": 50, "score_2": 101}, {"score_1": True, "score_2": 5},
                                   {"score": 50}])
def test_pairwise_invalid(item, fake, reply):
    with pytest.raises(JudgeError):
        judge.pairwise(item, "a", "b", SPEC, complete=fake(json.dumps(reply)))


def test_pairwise_retries(item, fake):
    c = fake(["nope", {"score_1": 10, "score_2": 20}])
    assert judge.pairwise(item, "a", "b", SPEC, complete=c)["score_2"] == 20.0
    assert len(c.calls) == 2

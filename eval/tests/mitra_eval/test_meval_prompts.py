from mitra_eval import prompts


def test_absolute_contains_all_parts(item):
    item = {**item, "ctx": "PRECEDING-CONTEXT"}
    t = prompts.absolute(item, "HYPOTHESIS-TEXT")
    for part in (item["src"], item["ref"], "HYPOTHESIS-TEXT", "PRECEDING-CONTEXT", "Classical Chinese"):
        assert part in t
    assert '{"score": <integer 1-100>}' in t  # doubled braces rendered as literal JSON


def test_pairwise_contains_all_parts_in_order(item):
    t = prompts.pairwise({**item, "ctx": "CTX"}, "FIRST-HYP", "SECOND-HYP")
    for part in (item["src"], item["ref"], "FIRST-HYP", "SECOND-HYP", "CTX"):
        assert part in t
    assert t.index("Translation 1:") < t.index("FIRST-HYP") < t.index("Translation 2:") < t.index("SECOND-HYP")
    assert "score_1" in t and "score_2" in t


def test_ctx_block_omitted_when_absent_or_empty(item):
    for it in (item, {**item, "ctx": ""}, {**item, "ctx": None}):
        assert "Preceding source context" not in prompts.absolute(it, "h")
        assert "Preceding source context" not in prompts.pairwise(it, "h1", "h2")
    assert "Preceding source context" in prompts.absolute({**item, "ctx": "x"}, "h")


def test_ctx_precedes_source(item):
    t = prompts.absolute({**item, "ctx": "CTX-TEXT"}, "h")
    assert t.index("CTX-TEXT") < t.index(item["src"]) < t.index(item["ref"])


def test_mqm_and_absolute_templates_differ(item):
    plain, mqm = prompts.absolute(item, "h"), prompts.absolute(item, "h", mqm=True)
    assert plain != mqm
    assert "MQM" in mqm and "MQM" not in plain
    assert '"errors"' in mqm and '"errors"' not in plain
    for part in (item["src"], item["ref"]):
        assert part in mqm


def test_braces_in_texts_are_safe(item):
    t = prompts.absolute({**item, "src": "{src}", "ref": "{0}"}, "{hyp} {x}")
    assert "{hyp} {x}" in t and "{src}" in t and "{0}" in t


def test_system_prompt_and_language_names(item):
    assert "Classical Chinese" in prompts.system(item)
    assert "Classical Tibetan" in prompts.system({**item, "lang": "bo"})
    assert "xx" in prompts.system({**item, "lang": "xx"})  # unknown code passes through
    assert "Classical Tibetan source" in prompts.absolute({**item, "lang": "bo"}, "h")


def test_version_is_stable_short_hash():
    v = prompts.version()
    assert v == prompts.version()
    assert len(v) == 12 and int(v, 16) >= 0


def test_version_changes_with_any_template(monkeypatch):
    base = prompts.version()
    seen = {base}
    for name in ("SYSTEM", "ABSOLUTE", "MQM", "PAIRWISE"):
        with monkeypatch.context() as m:
            m.setattr(prompts, name, getattr(prompts, name) + " changed")
            seen.add(prompts.version())
        assert prompts.version() == base
    assert len(seen) == 5

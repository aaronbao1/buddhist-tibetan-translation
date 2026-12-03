"""Offline unit tests for `tibetan_workflow.llm` and `tibetan_workflow.clients.dharmamitra_bo`."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tibetan_workflow.clients import dharmamitra_bo as DM
from tibetan_workflow.llm import backends as B
from tibetan_workflow.llm.jsonutil import extract_json


def test_extract_json_variants() -> None:
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('Here is the JSON:\n```json\n{"k": [1, 2]}\n```\nDone.') == {"k": [1, 2]}
    assert extract_json('Preamble text {"nested": {"ok": true}} trailing text') == {"nested": {"ok": True}}
    with pytest.raises(ValueError):
        extract_json("No JSON anywhere here")


def test_load_dotenv_does_not_overwrite_existing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text('GEMINI_API_KEY="from-file"\nCUSTOM_TEST_KEY=abc123\n', encoding="utf-8")
    monkeypatch.setenv("GEMINI_API_KEY", "already-set")
    monkeypatch.delenv("CUSTOM_TEST_KEY", raising=False)

    loaded = B.load_dotenv(paths=[env_file])
    assert "CUSTOM_TEST_KEY" in loaded
    assert B.os.environ["GEMINI_API_KEY"] == "already-set"
    assert B.os.environ["CUSTOM_TEST_KEY"] == "abc123"


def test_agy_backend_explicitly_blocked(tmp_path: Path) -> None:
    with pytest.raises(B.BackendError, match="agy:"):
        B.complete("agy:gemini-3.8-flash-high", "sys", "hello", cache_dir=tmp_path)


def test_echo_backend_and_disk_cache(tmp_path: Path) -> None:
    c1 = B.complete("echo:test", "sys", "line1\nfinal line", cache_dir=tmp_path)
    assert c1.text == "final line"
    assert c1.cached is False

    c2 = B.complete("echo:test", "sys", "line1\nfinal line", cache_dir=tmp_path)
    assert c2.text == "final line"
    assert c2.cached is True


def test_gemini_payload_thinking_level_and_thought_filter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    captured: dict[str, Any] = {}

    def fake_post(url: str, body: dict[str, Any], headers: dict[str, str], timeout: int) -> dict[str, Any]:
        captured["url"] = url
        captured["body"] = body
        captured["headers"] = headers
        return {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {"text": "internal reasoning trace...", "thought": True},
                            {"text": "Thus have I heard."},
                        ]
                    }
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 120,
                "candidatesTokenCount": 15,
                "thoughtsTokenCount": 80,
            },
        }

    monkeypatch.setattr(B, "_post_json", fake_post)
    c = B.complete("gemini:gemini-4-argon@high", "", "Passage to translate:\nའདི་སྐད།", cache_dir=tmp_path)
    assert c.text == "Thus have I heard."
    assert "systemInstruction" not in captured["body"]
    assert captured["body"]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "HIGH"}
    assert captured["url"].endswith("/models/gemini-4-argon:generateContent")
    assert c.input_tokens == 120
    assert c.output_tokens == 95  # 15 + 80 thoughts
    assert c.meta["thoughts_tokens"] == 80


def test_openai_payload_and_cost(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai")
    captured: dict[str, Any] = {}

    def fake_post(url: str, body: dict[str, Any], headers: dict[str, str], timeout: int) -> dict[str, Any]:
        captured["url"] = url
        captured["body"] = body
        return {
            "choices": [{"message": {"content": "Translated by GPT-5.4."}}],
            "usage": {"prompt_tokens": 500, "completion_tokens": 100, "completion_tokens_details": {"reasoning_tokens": 20}},
        }

    monkeypatch.setattr(B, "_post_json", fake_post)
    c = B.complete("openai:gpt-5.4@medium", "You translate.", "Source", cache_dir=tmp_path)
    assert c.text == "Translated by GPT-5.4."
    assert captured["body"]["model"] == "gpt-5.4"
    assert captured["body"]["reasoning_effort"] == "medium"

    nov, dec = B.compute_cost_usd({"gemini:gemini-4-argon@high": {"input": 1_000_000, "output": 1_000_000}})
    assert nov == 12.0
    assert dec == 24.0


def test_dharmamitra_bo_translate_and_shad_split_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    def fake_http(url: str, body: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        calls.append({"url": url, "body": body})
        txt = body["input_tibetan"]
        if len(calls) == 1 and "གཉིས་པ" in txt:
            raise DM.DmError("HTTP 524 timeout on long chunk")
        return {"translation": f"EN({len(txt)})"}

    monkeypatch.setattr(DM, "http_json", fake_http)
    long_tib = "དང་པོ་ནི་ཆོས་ཐམས་ཅད་སྟོང་པའོ། " * 8 + "གཉིས་པ་ནི་རྟེན་ཅིང་འབྲེལ་བར་འབྱུང་བའོ། " * 8
    tr, meta = DM.translate_tibetan(long_tib, cache_dir=tmp_path)
    assert meta["status"] == "ok_shad_split"
    assert meta["split_fallback"] is True
    assert tr.startswith("EN(")
    assert len(calls) >= 2
    assert calls[0]["url"] == DM.DM_CAT_TRANSLATE_URL
    assert calls[0]["body"]["target_language"] == "english"


def test_dharmamitra_bo_quotation_search_payload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_http(url: str, body: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        captured["url"] = url
        captured["body"] = body
        return {"results": [{"title": "D4017", "text": "འདི་སྐད་བདག་གིས་ཐོས་པ།"}]}

    monkeypatch.setattr(DM, "http_json", fake_http)
    res = DM.search_quotations("འདི་སྐད་བདག་གིས་ཐོས་པ།", cache_dir=tmp_path)
    assert res["status"] == "ok"
    assert len(res["results"]) == 1
    assert captured["url"] == DM.DM_PRIMARY_SEARCH_URL
    assert captured["body"]["input_encoding"] == "tibetan"
    assert captured["body"]["filter_source_language"] == "bo"
    assert captured["body"]["max_depth"] == 30

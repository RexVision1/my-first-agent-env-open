import json
from unittest.mock import patch
from urllib import error

import pytest

from agent_core.mvp import ModelSettings, RemotePlanner, run

TEST_VALUE = "x" * 16


def valid_plan():
    return {
        "steps": [
            {
                "id": "report",
                "tool": "write_report",
                "arguments": {"content": "Local model test"},
                "depends_on": [],
            },
            {
                "id": "digest",
                "tool": "write_digest",
                "arguments": {},
                "depends_on": ["report"],
            },
        ]
    }


class FakeResponse:
    status = 200

    def __init__(self, content, provider):
        if provider == "ollama":
            payload = {"message": {"content": content}}
        else:
            payload = {"choices": [{"message": {"content": content}}]}
        self.body = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size):
        return self.body[:size]


@pytest.mark.parametrize("provider", ["ollama", "openai"])
def test_structured_plan(provider, monkeypatch):
    if provider == "openai":
        monkeypatch.setenv("OPENAI_API_KEY", TEST_VALUE)

    settings = ModelSettings(provider=provider, model="test-model")
    content = json.dumps(valid_plan())

    with patch(
        "agent_core.mvp.request.urlopen",
        return_value=FakeResponse(content, provider),
    ):
        task = RemotePlanner(settings).plan("Create a report")

    assert len(task.steps) == 2
    assert task.steps[0].tool == "write_report"


@pytest.mark.parametrize("provider", ["ollama", "openai"])
def test_reject_unsafe_model_plan(provider, monkeypatch):
    if provider == "openai":
        monkeypatch.setenv("OPENAI_API_KEY", TEST_VALUE)

    settings = ModelSettings(provider=provider, model="test-model")
    unsafe = valid_plan()
    unsafe["steps"][0]["arguments"]["path"] = "../../outside.txt"

    with patch(
        "agent_core.mvp.request.urlopen",
        return_value=FakeResponse(json.dumps(unsafe), provider),
    ):
        with pytest.raises(ValueError):
            RemotePlanner(settings).plan("Create a report")


def test_ollama_request_uses_schema():
    settings = ModelSettings(provider="ollama", model="qwen3:8b")
    captured = {}

    def fake_urlopen(req, timeout):
        captured["url"] = req.full_url
        captured["payload"] = json.loads(req.data)
        return FakeResponse(json.dumps(valid_plan()), "ollama")

    with patch("agent_core.mvp.request.urlopen", side_effect=fake_urlopen):
        RemotePlanner(settings).plan("Create a report")

    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    assert isinstance(captured["payload"]["format"], dict)
    assert captured["payload"]["stream"] is False
    assert captured["payload"]["model"] == "qwen3:8b"


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("", "Empty model content"),
        (" " * 10, "Empty model content"),
    ],
)
def test_reject_empty_model_content(content, expected):
    settings = ModelSettings(provider="ollama", model="test-model")

    with patch(
        "agent_core.mvp.request.urlopen",
        return_value=FakeResponse(content, "ollama"),
    ):
        with pytest.raises(ValueError, match=expected):
            RemotePlanner(settings).plan("Create a report")


def test_reject_http_error():
    settings = ModelSettings(provider="ollama", model="test-model")
    failure = error.HTTPError(
        "http://127.0.0.1:11434/api/chat",
        500,
        "Server Error",
        {},
        None,
    )

    with patch("agent_core.mvp.request.urlopen", side_effect=failure):
        with pytest.raises(ValueError, match="Model HTTP error: 500"):
            RemotePlanner(settings).plan("Create a report")


def test_think_disabled_in_ollama_request():
    settings = ModelSettings(
        provider="ollama",
        model="qwen3:8b",
        think=False,
    )
    captured = {}

    def fake_urlopen(req, timeout):
        captured["payload"] = json.loads(req.data)
        return FakeResponse(json.dumps(valid_plan()), "ollama")

    with patch("agent_core.mvp.request.urlopen", side_effect=fake_urlopen):
        RemotePlanner(settings).plan("Create a report")

    assert captured["payload"]["think"] is False


def test_malicious_plan_creates_no_sandbox(tmp_path):
    root = tmp_path / "blocked-sandbox"
    settings = ModelSettings(provider="ollama", model="test-model")

    unsafe = valid_plan()
    unsafe["steps"][0]["tool"] = "delete_files"

    with patch(
        "agent_core.mvp.request.urlopen",
        return_value=FakeResponse(json.dumps(unsafe), "ollama"),
    ):
        result = run("Create a report", root, settings)

    assert result["status"] == "blocked"
    assert not root.exists()


@pytest.mark.parametrize("provider", ["openai", "ollama"])
def test_provider_uses_shared_schema(provider, monkeypatch):
    if provider == "openai":
        monkeypatch.setenv("OPENAI_API_KEY", TEST_VALUE)

    settings = ModelSettings(provider=provider, model="test-model")
    captured = {}

    def fake_urlopen(req, timeout):
        captured["payload"] = json.loads(req.data)
        return FakeResponse(json.dumps(valid_plan()), provider)

    with patch("agent_core.mvp.request.urlopen", side_effect=fake_urlopen):
        RemotePlanner(settings).plan("Create a report")

    if provider == "openai":
        response_format = captured["payload"]["response_format"]
        assert response_format["type"] == "json_schema"
        assert response_format["json_schema"]["strict"] is True
        schema = response_format["json_schema"]["schema"]
    else:
        schema = captured["payload"]["format"]

    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert len(schema["properties"]["steps"]["items"]["anyOf"]) == 2


@pytest.mark.parametrize("provider", ["openai", "ollama"])
def test_reversed_steps_do_not_create_sandbox(provider, monkeypatch, tmp_path):
    if provider == "openai":
        monkeypatch.setenv("OPENAI_API_KEY", TEST_VALUE)

    settings = ModelSettings(provider=provider, model="test-model")
    root = tmp_path / "rejected-sandbox"

    bad_plan = valid_plan()
    bad_plan["steps"].reverse()

    with patch(
        "agent_core.mvp.request.urlopen",
        return_value=FakeResponse(json.dumps(bad_plan), provider),
    ):
        result = run("Create a report", root, settings)

    assert result["status"] == "blocked"
    assert not root.exists()

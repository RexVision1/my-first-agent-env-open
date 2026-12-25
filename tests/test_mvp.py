import json
from pathlib import Path

import pytest

from agent_core.mvp import ModelSettings, RemotePlanner, run, settings_from_file


def test_mock_completes_with_evidence(tmp_path: Path):
    result = run("建立驗證報告：Hello", tmp_path, ModelSettings())
    assert result["status"] == "complete"
    assert all(item["verified"] for item in result["evidence"])
    assert result["checks"][0]["verified"]


def test_rejects_unsupported_task(tmp_path: Path):
    result = run("刪除全部檔案", tmp_path, ModelSettings())
    assert result["status"] == "blocked"
    assert not (tmp_path / "output").exists()


def test_second_run_blocks_overwrite(tmp_path: Path):
    prompt = "建立驗證報告：Hello"
    assert run(prompt, tmp_path, ModelSettings())["status"] == "complete"
    assert run(prompt, tmp_path, ModelSettings())["status"] == "blocked"


@pytest.mark.parametrize("provider", ["invalid", "", 5])
def test_invalid_provider_rejected(tmp_path: Path, provider):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"provider": provider}), encoding="utf-8")
    with pytest.raises(ValueError):
        settings_from_file(config)


def test_mock_config(tmp_path: Path):
    config = tmp_path / "config.json"
    config.write_text('{"provider": "mock"}', encoding="utf-8")
    assert settings_from_file(config) == ModelSettings()


def test_unknown_config_field_rejected(tmp_path: Path):
    config = tmp_path / "config.json"
    config.write_text('{"provider": "mock", "api_key": ""}', encoding="utf-8")
    with pytest.raises(ValueError):
        settings_from_file(config)


def test_remote_requires_model(tmp_path: Path):
    config = tmp_path / "config.json"
    config.write_text('{"provider": "ollama"}', encoding="utf-8")
    with pytest.raises(ValueError):
        settings_from_file(config)


def test_remote_rejects_nonloopback_endpoint():
    planner = RemotePlanner(ModelSettings("ollama", "example", "http://example.invalid:11434"))
    with pytest.raises(ValueError, match="loopback"):
        planner.plan("hello")


def test_openai_without_key_blocks(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = run("hello", tmp_path, ModelSettings("openai", "test-model"))
    assert result["status"] == "blocked"
    assert not (tmp_path / "output").exists()

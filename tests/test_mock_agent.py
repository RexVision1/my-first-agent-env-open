"""Offline tests for the minimal mock-agent execution loop."""

import json
from pathlib import Path

import pytest

from agent_core.mock_agent import OUTPUT, execute, main, plan


def test_mock_agent_creates_and_verifies_file(tmp_path: Path):
    report = execute("建立報告：hello world", tmp_path)
    assert report["status"] == "complete"
    assert report["planner"] == "offline-mock"
    assert report["evidence"][0]["verified"] is True
    assert report["evidence"][0]["sha256_hex"]
    assert (tmp_path / OUTPUT).read_text(encoding="utf-8") == "hello world\n"


@pytest.mark.parametrize(
    "prompt",
    [
        "hello",
        "建立報告：",
        "建立報告：   ",
        "建立報告：" + "x" * 2001,
    ],
)
def test_unsupported_or_invalid_prompt_fails_without_writing(
    tmp_path: Path, prompt: str
):
    with pytest.raises(ValueError):
        execute(prompt, tmp_path)
    assert not (tmp_path / OUTPUT).exists()


def test_refuses_to_overwrite(tmp_path: Path):
    execute("建立報告：first", tmp_path)
    with pytest.raises(ValueError, match="already exists"):
        execute("建立報告：second", tmp_path)
    assert (tmp_path / OUTPUT).read_text(encoding="utf-8") == "first\n"


def test_cli_success(tmp_path: Path, capsys):
    code = main(["--prompt", "建立報告：test", "--root", str(tmp_path)])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["status"] == "complete"


def test_cli_blocked(tmp_path: Path, capsys):
    code = main(["--prompt", "unsupported", "--root", str(tmp_path)])
    assert code == 1
    assert json.loads(capsys.readouterr().out)["status"] == "blocked"


def test_plan_rejects_unsupported_task():
    with pytest.raises(ValueError):
        plan("delete all files")

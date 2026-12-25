"""Portable tests for the two-step mock workflow."""

import json
from hashlib import sha256
from pathlib import Path

import pytest

from agent_core.workflow import MANIFEST, REPORT, execute, main


def test_creates_report_and_valid_manifest(tmp_path: Path):
    result = execute("建立雙步驟報告：hello", tmp_path)
    assert result["status"] == "complete"
    assert len(result["steps"]) == 2
    data = (tmp_path / REPORT).read_bytes()
    manifest = json.loads((tmp_path / MANIFEST).read_text(encoding="utf-8"))
    assert data == b"hello\n"
    assert manifest == {"report": REPORT.as_posix(), "sha256": sha256(data).hexdigest()}
    assert all(item["verified"] for item in result["evidence"])


@pytest.mark.parametrize("prompt", ["delete", "建立雙步驟報告：", "建立雙步驟報告： "])
def test_rejects_bad_tasks_without_writes(tmp_path: Path, prompt: str):
    with pytest.raises(ValueError):
        execute(prompt, tmp_path)
    assert not (tmp_path / REPORT).exists()


def test_refuses_overwrite(tmp_path: Path):
    execute("建立雙步驟報告：first", tmp_path)
    with pytest.raises(ValueError, match="already exists"):
        execute("建立雙步驟報告：second", tmp_path)
    assert (tmp_path / REPORT).read_text(encoding="utf-8") == "first\n"


def test_rejects_preexisting_manifest(tmp_path: Path):
    (tmp_path / "output").mkdir()
    (tmp_path / MANIFEST).write_text("existing", encoding="utf-8")
    with pytest.raises(ValueError, match="already exists"):
        execute("建立雙步驟報告：test", tmp_path)
    assert not (tmp_path / REPORT).exists()


def test_cli_success_and_failure(tmp_path: Path, capsys):
    assert main(["--prompt", "建立雙步驟報告：hi", "--root", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "complete"
    assert main(["--prompt", "delete", "--root", str(tmp_path)]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "blocked"

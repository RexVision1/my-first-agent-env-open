"""Offline tests for bounded Mock coding and repair."""

import hashlib
import json

import pytest

from agent_core.coding_demo import main
from agent_core.coding_pipeline import run_pipeline


def test_repair_loop_succeeds_on_second_attempt(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    result = run_pipeline(tmp_path / "mvp-sandbox-repair", max_attempts=2)

    assert result["status"] == "COMPLETE"
    assert len(result["attempts"]) == 2

    first, second = result["attempts"]
    assert first.attempt == 1
    assert first.review_pass is False
    assert first.pytest_pass is False
    assert first.passed is False

    assert second.attempt == 2
    assert second.review_pass is True
    assert second.ruff_pass is True
    assert second.pytest_pass is True
    assert second.passed is True


def test_max_attempts_one_blocks_without_repair(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    result = run_pipeline(tmp_path / "mvp-sandbox-once", max_attempts=1)

    assert result["status"] == "BLOCKED"
    assert len(result["attempts"]) == 1
    assert result["attempts"][0].passed is False


def test_reject_creates_no_sandbox(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    code = main(["--reject", "--root", "mvp-sandbox-rejected"])

    assert code == 2
    assert not (tmp_path / "mvp-sandbox-rejected").exists()


def test_approved_demo_completes(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    code = main(["--approve", "--root", "mvp-sandbox-demo", "--max-attempts", "2"])

    assert code == 0
    output = capsys.readouterr().out

    assert "Attempt 1" in output
    assert "Attempt 2" in output
    assert "SHA-256 verification: PASS" in output
    assert "COMPLETE" in output


def test_evidence_matches_actual_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    root = tmp_path / "mvp-sandbox-hashes"
    result = run_pipeline(root)

    assert result["evidence_pass"] is True

    saved = json.loads((root / "sha256.json").read_text(encoding="utf-8"))
    for filename, digest in saved.items():
        assert hashlib.sha256((root / filename).read_bytes()).hexdigest() == digest


def test_rejects_existing_sandbox(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    root = tmp_path / "mvp-sandbox-existing"
    root.mkdir()
    marker = root / "important.txt"
    marker.write_text("preserve", encoding="utf-8")

    with pytest.raises(ValueError):
        run_pipeline(root)

    assert marker.read_text(encoding="utf-8") == "preserve"


def test_rejects_path_outside_workspace(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.chdir(workspace)

    with pytest.raises(ValueError):
        run_pipeline(tmp_path / "outside")


@pytest.mark.parametrize("attempts", [0, -1, 4, 100])
def test_rejects_invalid_attempt_limits(tmp_path, monkeypatch, attempts):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValueError):
        run_pipeline(tmp_path / "mvp-sandbox-invalid", max_attempts=attempts)

    assert not (tmp_path / "mvp-sandbox-invalid").exists()

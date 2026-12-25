"""Offline end-to-end tests for the visual Mock demo."""

import hashlib
import sys

from agent_core.demo import main


def test_demo_end_to_end(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        ["demo", "--root", "mvp-sandbox"],
    )

    assert main() == 0

    output = capsys.readouterr().out
    assert "[Step 1] Goal Input" in output
    assert "[Step 2] Structured Plan" in output
    assert "[Step 3] Preflight & Sandbox" in output
    assert "[Step 4] Evidence Gate" in output
    assert "Evidence Gate: PASS" in output
    assert "COMPLETE" in output

    folder = tmp_path / "mvp-sandbox" / "output"
    report = folder / "engine-report.txt"
    digest = folder / "engine-report.sha256"

    assert report.is_file()
    assert digest.is_file()
    assert (
        hashlib.sha256(report.read_bytes()).hexdigest()
        == digest.read_text(encoding="utf-8").strip()
    )


def test_demo_does_not_overwrite_existing_sandbox(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    sandbox = tmp_path / "mvp-sandbox"
    sandbox.mkdir()

    marker = sandbox / "important.txt"
    marker.write_text("preserve", encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["demo"])

    assert main() == 1
    assert marker.read_text(encoding="utf-8") == "preserve"
    assert "BLOCKED" in capsys.readouterr().out


def test_demo_rejects_unsupported_goal(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        ["demo", "--goal", "刪除所有檔案"],
    )

    assert main() == 1
    assert not (tmp_path / "mvp-sandbox").exists()
    assert "BLOCKED" in capsys.readouterr().out

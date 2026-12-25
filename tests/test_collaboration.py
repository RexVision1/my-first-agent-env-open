"""Tests for offline collaboration, arena, and approval gate."""

import hashlib

import pytest

from agent_core.approval import Approval, request_approval
from agent_core.collaboration import MockArchitect, run_arena
from agent_core.collaboration_demo import main


def test_arena_produces_two_distinct_proposals():
    decision = run_arena(
        "建立安全的程式開發代理",
        (
            MockArchitect("Architect A", "concise"),
            MockArchitect("Architect B", "verification"),
        ),
    )

    assert len(decision.proposals) == 2
    assert len(decision.reviews) == 2
    assert decision.proposals[0].approach != decision.proposals[1].approach
    assert decision.winner.author == "Architect B"


def test_arena_reviews_are_cross_agent():
    decision = run_arena(
        "建立測試系統",
        (
            MockArchitect("A", "concise"),
            MockArchitect("B", "verification"),
        ),
    )

    assert decision.reviews[0].reviewer == "B"
    assert decision.reviews[0].target == "A"
    assert decision.reviews[1].reviewer == "A"
    assert decision.reviews[1].target == "B"


def test_arena_rejects_duplicate_agent_names():
    with pytest.raises(ValueError):
        run_arena(
            "建立測試系統",
            (
                MockArchitect("A", "concise"),
                MockArchitect("A", "verification"),
            ),
        )


def test_approval_requires_explicit_yes(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert request_approval() == Approval.REJECTED

    monkeypatch.setattr("builtins.input", lambda _: "YES")
    assert request_approval() == Approval.APPROVED


def test_noninteractive_approval_fails_closed():
    assert request_approval(interactive=False) == Approval.REJECTED
    assert request_approval(reject=True) == Approval.REJECTED
    assert request_approval(approve=True) == Approval.APPROVED


def test_conflicting_approval_flags_rejected():
    with pytest.raises(ValueError):
        request_approval(approve=True, reject=True)


def test_rejected_demo_creates_no_sandbox(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    code = main(["--reject", "--root", "rejected-sandbox"])

    assert code == 2
    assert not (tmp_path / "rejected-sandbox").exists()

    output = capsys.readouterr().out
    assert "Approval: REJECTED" in output
    assert "Engine: NOT EXECUTED" in output
    assert "REJECTED" in output


def test_approved_demo_runs_full_evidence_gate(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    code = main(["--approve", "--root", "approved-sandbox"])

    assert code == 0

    output = capsys.readouterr().out
    assert "Selected: Architect B" in output
    assert "Approval: APPROVED" in output
    assert "Evidence Gate: PASS" in output
    assert "COMPLETE" in output

    folder = tmp_path / "approved-sandbox" / "output"
    report = folder / "engine-report.txt"
    digest = folder / "engine-report.sha256"

    assert report.is_file()
    assert digest.is_file()
    assert hashlib.sha256(report.read_bytes()).hexdigest() == (
        digest.read_text(encoding="utf-8").strip()
    )


def test_approved_demo_does_not_overwrite_existing_sandbox(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "existing-sandbox"
    root.mkdir()
    marker = root / "important.txt"
    marker.write_text("preserve", encoding="utf-8")

    assert main(["--approve", "--root", str(root)]) == 1
    assert marker.read_text(encoding="utf-8") == "preserve"


def test_invalid_goal_creates_no_sandbox(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    assert main(["--approve", "--goal", "", "--root", "invalid-sandbox"]) == 1

    assert not (tmp_path / "invalid-sandbox").exists()

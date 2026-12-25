"""Tests for the complete offline unified workflow."""

import hashlib
import json

import pytest

from agent_core import unified
from agent_core.coding_agents import ProposalCodingAgent
from agent_core.unified_demo import main


def test_rejected_gate_never_constructs_coder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "mvp-sandbox-rejected"

    def forbidden_coder(_proposal):
        pytest.fail("Coding Agent must not be constructed")

    def forbidden_pipeline(*args, **kwargs):
        pytest.fail("Repair Pipeline must not be called")

    monkeypatch.setattr(unified, "ProposalCodingAgent", forbidden_coder)
    monkeypatch.setattr(unified, "run_pipeline", forbidden_pipeline)

    result = unified.run_unified(
        "Build verified MVP",
        root,
        reject=True,
        interactive=False,
    )

    assert result.status == "REJECTED"
    assert result.coding_calls == 0
    assert result.evidence_pass is False
    assert not root.exists()


def test_approved_pipeline_uses_winner_proposal(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    captured = {}
    original = ProposalCodingAgent

    def capture_coder(proposal):
        captured["proposal"] = proposal
        return original(proposal)

    monkeypatch.setattr(unified, "ProposalCodingAgent", capture_coder)

    root = tmp_path / "mvp-sandbox-handoff"
    result = unified.run_unified(
        "Build verified MVP",
        root,
        approve=True,
        interactive=False,
    )

    assert result.status == "COMPLETE"
    assert captured["proposal"] is result.decision.winner
    assert result.decision.winner.author == "Architect B"
    assert result.coding_calls == 2
    assert result.attempts == 2


def test_unified_manifest_has_real_evidence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "mvp-sandbox-evidence"

    result = unified.run_unified(
        "Build verified MVP",
        root,
        approve=True,
        interactive=False,
    )

    assert result.evidence_pass is True
    manifest_file = root / "unified-manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))

    assert manifest["status"] == "COMPLETE"
    assert manifest["approval"] == "approved"
    assert manifest["arena"]["winner"]["author"] == "Architect B"
    assert manifest["coding"]["calls"] == 2
    assert manifest["repair"]["attempt_count"] == 2
    assert manifest["repair"]["attempts"][0]["passed"] is False
    assert manifest["repair"]["attempts"][1]["passed"] is True
    assert manifest["evidence"]["gate"] == "PASS"

    for name, digest in manifest["evidence"]["artifact_sha256"].items():
        actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
        assert actual == digest

    saved_digest = (
        (root / "unified-manifest.sha256").read_text(encoding="utf-8").strip()
    )

    assert hashlib.sha256(manifest_file.read_bytes()).hexdigest() == saved_digest


def test_exhausted_repair_remains_blocked(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "mvp-sandbox-blocked"

    result = unified.run_unified(
        "Build verified MVP",
        root,
        approve=True,
        interactive=False,
        max_attempts=1,
    )

    assert result.status == "BLOCKED"
    assert result.evidence_pass is False
    assert result.coding_calls == 1
    assert result.attempts == 1

    manifest = json.loads((root / "unified-manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "BLOCKED"
    assert manifest["evidence"]["gate"] == "BLOCKED"


def test_rejected_demo_has_no_sandbox(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "mvp-sandbox-cli-reject"

    code = main(["--reject", "--root", str(root)])

    assert code == 2
    assert not root.exists()
    assert "Coding Agent calls: 0" in capsys.readouterr().out


def test_approved_demo_completes(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    code = main(
        [
            "--approve",
            "--root",
            "mvp-sandbox-cli-success",
            "--max-attempts",
            "2",
        ]
    )

    assert code == 0
    output = capsys.readouterr().out
    assert "Selected: Architect B" in output
    assert "Attempt 1" in output
    assert "Attempt 2" in output
    assert "Evidence Gate: PASS" in output
    assert "COMPLETE" in output


def test_blocked_demo_returns_failure(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    code = main(
        [
            "--approve",
            "--root",
            "mvp-sandbox-cli-blocked",
            "--max-attempts",
            "1",
        ]
    )

    assert code == 1
    output = capsys.readouterr().out
    assert "Evidence Gate: BLOCKED" in output
    assert "BLOCKED" in output


def test_existing_sandbox_is_never_overwritten(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "mvp-sandbox-existing"
    root.mkdir()
    marker = root / "important.txt"
    marker.write_text("preserve", encoding="utf-8")

    with pytest.raises(ValueError):
        unified.run_unified(
            "Build verified MVP",
            root,
            approve=True,
            interactive=False,
        )

    assert marker.read_text(encoding="utf-8") == "preserve"


def test_rejects_outside_workspace(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.chdir(workspace)

    with pytest.raises(ValueError):
        unified.run_unified(
            "Build verified MVP",
            tmp_path / "outside",
            approve=True,
            interactive=False,
        )

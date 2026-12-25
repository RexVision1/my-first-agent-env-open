"""Multi-file contract, reviewer, approval, and tamper regression tests."""

import hashlib
import json

import pytest

from agent_core.evidence_integrity import verify_evidence
from agent_core.multi_contract import multi_contract_from_goal
from agent_core.multi_demo import main
from agent_core.multi_workflow import (
    MultiFileReviewer,
    generate_files,
    run_multi_workflow,
)


@pytest.mark.parametrize("goal,operation", [("兩數相加", "+"), ("兩數相乘", "*")])
def test_distinct_multi_contracts(goal, operation):
    contract = multi_contract_from_goal(goal)
    assert contract.operation == operation
    assert len(set(contract.artifacts)) == 3
    assert len(contract.digest()) == 64


@pytest.mark.parametrize("goal", ["兩數相加", "兩數相乘"])
def test_reviewer_rejects_broken_import_and_accepts_repair(goal):
    contract = multi_contract_from_goal(goal)
    reviewer = MultiFileReviewer()
    assert not reviewer.review(contract, generate_files(contract, 1))[0]
    assert reviewer.review(contract, generate_files(contract, 2))[0]


def test_reviewer_rejects_tampered_integration_test():
    contract = multi_contract_from_goal("兩數相乘")
    files = generate_files(contract, 2)
    files[contract.test_module] = files[contract.test_module].replace("== 6", "== 5")
    assert not MultiFileReviewer().review(contract, files)[0]


@pytest.mark.parametrize("goal", ["幫我寫程式", "相加又相乘", "", "x" * 1001])
def test_unsupported_goal_fails_closed(goal):
    with pytest.raises(ValueError):
        multi_contract_from_goal(goal)


def test_reject_creates_no_sandbox(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "rejected"
    result = run_multi_workflow("兩數相加", root, reject=True)
    assert result["status"] == "REJECTED"
    assert result["coding_calls"] == 0
    assert not root.exists()


def test_repair_and_independent_verification(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "complete"
    result = run_multi_workflow("兩數相乘", root, approve=True)
    assert result["status"] == "COMPLETE"
    assert len(result["attempts"]) == 2
    assert not result["attempts"][0]["passed"]
    assert result["attempts"][1]["passed"]
    assert verify_evidence(root).passed
    manifest = json.loads((root / "contract-manifest.json").read_text(encoding="utf-8"))
    assert set(manifest["evidence"]["artifact_sha256"]) == {
        "core_multiply.py",
        "service_multiply.py",
        "test_multi_multiply.py",
    }
    assert (
        manifest["task_contract_sha256"]
        == multi_contract_from_goal("兩數相乘").digest()
    )


def test_tamper_and_missing_artifact_fail(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "tamper"
    assert run_multi_workflow("兩數相加", root, approve=True)["status"] == "COMPLETE"
    target = root / "service_add.py"
    original = target.read_bytes()
    target.write_bytes(original + b"# tampered\n")
    check = verify_evidence(root)
    assert not check.passed
    assert any("Tampered" in reason for reason in check.findings)
    target.unlink()
    assert not verify_evidence(root).passed


def test_contract_hash_tamper_fails_even_with_resigned_manifest(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "contract-tamper"
    assert run_multi_workflow("兩數相加", root, approve=True)["status"] == "COMPLETE"
    path = root / "contract-manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["task_contract"]["operation"] = "*"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    (root / "contract-manifest.sha256").write_text(
        hashlib.sha256(path.read_bytes()).hexdigest() + "\n", encoding="utf-8"
    )
    assert not verify_evidence(root).passed


def test_blocked_evidence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "blocked"
    result = run_multi_workflow("兩數相加", root, approve=True, max_attempts=1)
    assert result["status"] == "BLOCKED"
    assert not verify_evidence(root).passed


def test_cli_verify_only_detects_tamper(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "cli"
    assert run_multi_workflow("兩數相加", root, approve=True)["status"] == "COMPLETE"
    assert main(["--root", str(root), "--verify-only"]) == 0
    (root / "core_add.py").write_text("broken", encoding="utf-8")
    assert main(["--root", str(root), "--verify-only"]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_existing_sandbox_preserved(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "existing"
    root.mkdir()
    marker = root / "important.txt"
    marker.write_text("preserve", encoding="utf-8")
    with pytest.raises(ValueError):
        run_multi_workflow("兩數相加", root, approve=True)
    assert marker.read_text(encoding="utf-8") == "preserve"

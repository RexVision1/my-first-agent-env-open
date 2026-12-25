"""Regression and cross-stage contract tests."""

import hashlib
import json

import pytest

from agent_core import contract_workflow
from agent_core.contract_demo import main
from agent_core.spec_reviewer import SpecificationReviewer, build_contract_tests
from agent_core.task_contract import contract_from_goal


@pytest.mark.parametrize(
    "goal,module,fn",
    [
        ("兩數相加", "calculator_add.py", "add"),
        ("兩數相乘", "calculator_multiply.py", "multiply"),
    ],
)
def test_different_goals_generate_different_artifacts(
    tmp_path, monkeypatch, goal, module, fn
):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / f"sandbox-{fn}"

    result = contract_workflow.run_contract_workflow(goal, root, approve=True)

    assert result["status"] == "COMPLETE"
    assert result["coding_calls"] == 2
    assert (root / module).exists()
    assert f"def {fn}(" in (root / module).read_text(encoding="utf-8")

    manifest = json.loads((root / "contract-manifest.json").read_text(encoding="utf-8"))

    assert manifest["task_contract"]["module"] == module
    assert manifest["handoff"]["winner_author"] == "Architect B"
    assert manifest["repair"]["attempts"][0]["passed"] is False
    assert manifest["repair"]["attempts"][1]["passed"] is True

    for name, expected in manifest["evidence"]["artifact_sha256"].items():
        actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
        assert actual == expected

    actual_manifest_hash = hashlib.sha256(
        (root / "contract-manifest.json").read_bytes()
    ).hexdigest()

    saved_manifest_hash = (
        (root / "contract-manifest.sha256").read_text(encoding="utf-8").strip()
    )

    assert actual_manifest_hash == saved_manifest_hash


def test_reject_never_constructs_coder_or_creates_sandbox(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "rejected"

    def forbidden(*args, **kwargs):
        pytest.fail("Coder must never be constructed")

    monkeypatch.setattr(contract_workflow, "ContractCodingAgent", forbidden)

    result = contract_workflow.run_contract_workflow("兩數相加", root, reject=True)

    assert result["status"] == "REJECTED"
    assert result["coding_calls"] == 0
    assert not root.exists()


def test_exhaustion_blocks_evidence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "blocked"

    result = contract_workflow.run_contract_workflow(
        "兩數相乘",
        root,
        approve=True,
        max_attempts=1,
    )

    assert result["status"] == "BLOCKED"
    assert result["evidence_pass"] is False

    manifest = json.loads((root / "contract-manifest.json").read_text(encoding="utf-8"))

    assert manifest["evidence"]["gate"] == "BLOCKED"


def test_reviewer_rejects_wrong_operator_and_tampered_tests():
    contract = contract_from_goal("兩數相乘")
    tests = build_contract_tests(contract)
    reviewer = SpecificationReviewer()

    source = "def multiply(a: int, b: int) -> int:\n    return a * b\n"

    assert reviewer.review(contract, source, tests)[0]

    wrong_operator = source.replace("a * b", "a + b")
    assert not reviewer.review(contract, wrong_operator, tests)[0]

    tampered_tests = tests.replace("== 6", "== 5")
    assert not reviewer.review(contract, source, tampered_tests)[0]

    wrong_signature = source.replace("a: int", "a: str")
    assert not reviewer.review(contract, wrong_signature, tests)[0]


@pytest.mark.parametrize(
    "goal",
    ["幫我寫程式", "相加又相乘", "", "x" * 1001],
)
def test_ambiguous_or_unsupported_goals_fail_closed(goal):
    with pytest.raises(ValueError):
        contract_from_goal(goal)


def test_cli_success(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    code = main(
        [
            "--goal",
            "兩數相乘",
            "--root",
            "sandbox-demo",
            "--approve",
        ]
    )

    assert code == 0

    output = capsys.readouterr().out
    assert "calculator_multiply.py" in output
    assert "Evidence Gate: PASS" in output


def test_existing_sandbox_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "existing"
    root.mkdir()

    marker = root / "important.txt"
    marker.write_text("preserve", encoding="utf-8")

    with pytest.raises(ValueError):
        contract_workflow.run_contract_workflow("兩數相加", root, approve=True)

    assert marker.read_text(encoding="utf-8") == "preserve"

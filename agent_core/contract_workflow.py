"""Goal → real Arena proposal → approval → contract-aware coding → evidence."""

from __future__ import annotations

import hashlib
import json
import platform
import sys
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from agent_core.approval import Approval, request_approval
from agent_core.coding_pipeline import run_tool, sandbox_path
from agent_core.collaboration import MockArchitect, decision_as_dict, run_arena
from agent_core.spec_reviewer import SpecificationReviewer, build_contract_tests
from agent_core.task_contract import TaskContract, contract_from_goal


def tool_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "not installed"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass(frozen=True)
class WinningTaskProposal:
    """Immutable Arena winner + goal-specific executable task contract."""

    proposal: object
    contract: TaskContract
    contract_sha256: str


class ContractCodingAgent:
    """Trusted deterministic template; must receive the actual winner proposal."""

    def __init__(self, handoff: WinningTaskProposal):
        proposal = handoff.proposal
        contract = handoff.contract
        if handoff.contract_sha256 != contract.digest():
            raise ValueError("Contract digest mismatch")
        if getattr(proposal, "goal", None) != contract.goal:
            raise ValueError("Winner proposal and contract goal differ")
        if getattr(proposal, "title", None) != "Verification-first implementation":
            raise ValueError("Unsupported winning proposal")
        self.proposal = proposal
        self.contract = contract
        self.calls = 0

    def generate(self, attempt: int) -> str:
        self.calls += 1
        if attempt < 1:
            raise ValueError("Attempt must be positive")
        # First attempt deliberately violates the contract, second repairs it.
        op = (
            ("-" if self.contract.operator == "+" else "+")
            if attempt == 1
            else self.contract.operator
        )
        return (
            f"def {self.contract.function}(a: int, b: int) -> int:\n"
            f"    return a {op} b\n"
        )


def _verify_manifest(root: Path) -> bool:
    manifest_path = root / "contract-manifest.json"
    saved = json.loads(manifest_path.read_text(encoding="utf-8"))
    if saved["evidence"]["gate"] != "PASS":
        return False
    if (
        digest(manifest_path)
        != (root / "contract-manifest.sha256").read_text(encoding="utf-8").strip()
    ):
        return False
    for name, expected in saved["evidence"]["artifact_sha256"].items():
        path = root / name
        if path.is_symlink() or not path.is_file() or digest(path) != expected:
            return False
    return True


def run_contract_workflow(
    goal: str,
    root: Path,
    *,
    approve: bool = False,
    reject: bool = False,
    interactive: bool = False,
    max_attempts: int = 2,
) -> dict:
    if approve and reject:
        raise ValueError("Conflicting approval flags")
    if not 1 <= max_attempts <= 3:
        raise ValueError("max_attempts must be 1..3")
    contract = contract_from_goal(goal)
    root = sandbox_path(Path(root))
    decision = run_arena(
        goal,
        (
            MockArchitect("Architect A", "concise"),
            MockArchitect("Architect B", "verification"),
        ),
    )
    approval = request_approval(approve=approve, reject=reject, interactive=interactive)
    if approval != Approval.APPROVED:
        return {
            "status": "REJECTED",
            "approval": approval.value,
            "coding_calls": 0,
            "root": None,
            "evidence_pass": False,
            "arena": decision_as_dict(decision),
            "contract": contract.payload(),
            "attempts": [],
        }

    handoff = WinningTaskProposal(decision.winner, contract, contract.digest())
    coder = ContractCodingAgent(handoff)
    reviewer = SpecificationReviewer()
    root.mkdir(parents=True, exist_ok=False)
    tests = build_contract_tests(contract)
    test_name = f"test_{contract.task_id.replace('-', '_')}.py"
    (root / test_name).write_text(tests, encoding="utf-8", newline="\n")
    attempts = []
    complete = False
    for attempt in range(1, max_attempts + 1):
        source = coder.generate(attempt)
        (root / contract.module).write_text(source, encoding="utf-8", newline="\n")
        review_pass, review_message = reviewer.review(contract, source, tests)
        tool_results = {}
        for label, module, args in (
            ("ruff", "ruff", ("check", "--no-cache", contract.module, test_name)),
            ("pytest", "pytest", ("-q", "-p", "no:cacheprovider", test_name)),
        ):
            try:
                result = run_tool(root, module, *args)
                tool_results[label] = {
                    "pass": result.returncode == 0,
                    "exit_code": result.returncode,
                    "stdout": result.stdout[-12000:],
                    "stderr": result.stderr[-12000:],
                }
            except Exception as exc:
                # Fail closed, including subprocess timeout or tool launch failure.
                tool_results[label] = {
                    "pass": False,
                    "exit_code": None,
                    "stdout": "",
                    "stderr": f"{type(exc).__name__}: {exc}",
                }
        passed = review_pass and all(item["pass"] for item in tool_results.values())
        attempts.append(
            {
                "attempt": attempt,
                "review_pass": review_pass,
                "review_message": review_message,
                "ruff": tool_results["ruff"],
                "pytest": tool_results["pytest"],
                "passed": passed,
            }
        )
        if passed:
            complete = True
            break

    artifacts = {name: digest(root / name) for name in (contract.module, test_name)}
    manifest = {
        "schema_version": 1,
        "goal": goal,
        "task_contract": contract.payload(),
        "task_contract_sha256": contract.digest(),
        "arena": decision_as_dict(decision),
        "approval": approval.value,
        "handoff": {
            "winner_author": decision.winner.author,
            "winner_title": decision.winner.title,
            "contract_sha256": handoff.contract_sha256,
            "coding_calls": coder.calls,
        },
        "repair": {"max_attempts": max_attempts, "attempts": attempts},
        "evidence": {
            "gate": "PASS" if complete else "BLOCKED",
            "artifact_sha256": artifacts,
            "environment": {
                "python": sys.version.split()[0],
                "platform": platform.platform(),
                "ruff": tool_version("ruff"),
                "pytest": tool_version("pytest"),
            },
            "commands": [
                f"python -I -m ruff check --no-cache {contract.module} {test_name}",
                f"python -I -m pytest -q -p no:cacheprovider {test_name}",
            ],
            "timeout_seconds": 10,
        },
        "status": "COMPLETE" if complete else "BLOCKED",
    }
    manifest_path = root / "contract-manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (root / "contract-manifest.sha256").write_text(
        digest(manifest_path) + "\n", encoding="utf-8", newline="\n"
    )
    evidence_pass = complete and _verify_manifest(root)
    return {
        "status": "COMPLETE" if evidence_pass else "BLOCKED",
        "approval": approval.value,
        "coding_calls": coder.calls,
        "root": str(root),
        "evidence_pass": evidence_pass,
        "arena": manifest["arena"],
        "contract": contract.payload(),
        "attempts": attempts,
    }

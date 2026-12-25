"""Unified offline Agent workflow with fail-closed approval and evidence."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from agent_core.approval import Approval, request_approval
from agent_core.coding_agents import ProposalCodingAgent
from agent_core.coding_pipeline import run_pipeline, sandbox_path
from agent_core.collaboration import (
    ArenaDecision,
    MockArchitect,
    decision_as_dict,
    run_arena,
)


@dataclass(frozen=True)
class UnifiedResult:
    status: str
    approval: str
    decision: ArenaDecision
    root: str | None
    attempts: int
    evidence_pass: bool
    coding_calls: int


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_manifest(
    root: Path,
    *,
    goal: str,
    decision: ArenaDecision,
    pipeline: dict,
    coding_calls: int,
) -> bool:
    """Write a unified manifest and verify its referenced artifacts."""

    if root.is_symlink():
        raise ValueError("Sandbox root cannot be a symlink")

    # A failed repair must never be represented as verified success.
    completed = (
        pipeline["status"] == "COMPLETE"
        and pipeline["evidence_pass"] is True
        and bool(pipeline["attempts"])
        and pipeline["attempts"][-1].passed
    )

    artifact_names = (
        "calculator.py",
        "test_calculator.py",
        "verification-report.json",
        "sha256.json",
    )

    hashes: dict[str, str] = {}
    for name in artifact_names:
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing or unsafe artifact: {name}")
        hashes[name] = sha256(path)

    manifest = {
        "schema_version": 1,
        "goal": goal,
        "arena": decision_as_dict(decision),
        "approval": Approval.APPROVED.value,
        "coding": {
            "proposal_author": decision.winner.author,
            "proposal_title": decision.winner.title,
            "calls": coding_calls,
            "mode": "trusted_mock",
        },
        "repair": {
            "status": pipeline["status"],
            "attempt_count": len(pipeline["attempts"]),
            "attempts": [
                asdict(attempt) | {"passed": attempt.passed}
                for attempt in pipeline["attempts"]
            ],
        },
        "evidence": {
            "gate": "PASS" if completed else "BLOCKED",
            "artifact_sha256": hashes,
        },
        "status": "COMPLETE" if completed else "BLOCKED",
    }

    manifest_path = root / "unified-manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    manifest_digest = sha256(manifest_path)
    digest_path = root / "unified-manifest.sha256"
    digest_path.write_text(
        manifest_digest + "\n",
        encoding="utf-8",
        newline="\n",
    )

    # Independent read-back verification of the actual saved bytes.
    saved_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    saved_digest = digest_path.read_text(encoding="utf-8").strip()

    manifest_valid = sha256(manifest_path) == saved_digest
    artifacts_valid = all(
        (root / name).is_file()
        and not (root / name).is_symlink()
        and sha256(root / name) == digest
        for name, digest in saved_manifest["evidence"]["artifact_sha256"].items()
    )

    # Also verify the original pipeline's hash ledger, not merely its hash.
    ledger = json.loads((root / "sha256.json").read_text(encoding="utf-8"))
    ledger_valid = set(ledger) == {"calculator.py", "verification-report.json"} and all(
        sha256(root / name) == digest for name, digest in ledger.items()
    )

    return completed and manifest_valid and artifacts_valid and ledger_valid


def run_unified(
    goal: str,
    root: Path,
    *,
    approve: bool = False,
    reject: bool = False,
    interactive: bool = True,
    max_attempts: int = 2,
) -> UnifiedResult:
    # Validate inputs before any possible filesystem write.
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("Goal must not be empty")
    if len(goal) > 1000 or "\x00" in goal:
        raise ValueError("Invalid goal")
    if not 1 <= max_attempts <= 3:
        raise ValueError("max_attempts must be between 1 and 3")
    if approve and reject:
        raise ValueError("Cannot approve and reject simultaneously")

    root = sandbox_path(Path(root))

    agents = (
        MockArchitect("Architect A", "concise"),
        MockArchitect("Architect B", "verification"),
    )
    decision = run_arena(goal, agents)

    approval = request_approval(
        approve=approve,
        reject=reject,
        interactive=interactive,
    )

    if approval != Approval.APPROVED:
        return UnifiedResult(
            status="REJECTED",
            approval=approval.value,
            decision=decision,
            root=None,
            attempts=0,
            evidence_pass=False,
            coding_calls=0,
        )

    # The winner is passed directly into the actual coding adapter.
    coder = ProposalCodingAgent(decision.winner)
    pipeline = run_pipeline(
        root,
        max_attempts=max_attempts,
        coder=coder,
    )

    evidence_pass = write_manifest(
        root,
        goal=goal,
        decision=decision,
        pipeline=pipeline,
        coding_calls=coder.calls,
    )

    return UnifiedResult(
        status="COMPLETE" if evidence_pass else "BLOCKED",
        approval=approval.value,
        decision=decision,
        root=str(root),
        attempts=len(pipeline["attempts"]),
        evidence_pass=evidence_pass,
        coding_calls=coder.calls,
    )

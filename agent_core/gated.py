"""Evidence-gated execution; tool success alone never completes a task."""

from __future__ import annotations

import json
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from agent_core.contracts import Status, TaskContract
from agent_core.engine import Step, StepStatus, Tool, run_plan
from agent_core.evidence import evaluate_files


def run_gated(
    steps: tuple[Step, ...],
    root: Path,
    tools: dict[str, Tool],
    contract: TaskContract,
    file_requirements: dict[str, str],
    digest_pairs: tuple[tuple[str, str], ...] = (),
) -> dict:
    """Run an allowlisted plan, then independently check required file evidence.

    Digest pairs are (report requirement, digest requirement). The digest file
    must contain the hexadecimal SHA-256 of the report's exact bytes.
    """
    status, trace = run_plan(steps, root, tools)
    output = {
        "task_id": contract.task_id,
        "status": "blocked",
        "execution_status": status.value,
        "steps": [{**asdict(s), "status": s.status.value} for s in trace],
        "evidence": [],
        "checks": [],
        "limitations": "Checks local files and digests, not factual correctness.",
    }
    if status != StepStatus.COMPLETE:
        return output

    file_status, evidence = evaluate_files(contract, root, file_requirements)
    output["evidence"] = [asdict(item) for item in evidence]
    if file_status != Status.COMPLETE:
        return output

    base = root.resolve()
    for source_key, digest_key in digest_pairs:
        if (
            source_key not in contract.required_evidence
            or digest_key not in contract.required_evidence
        ):
            output["checks"].append(
                {"pair": [source_key, digest_key], "verified": False}
            )
            return output
        source = next(item for item in evidence if item.requirement == source_key)
        digest = next(item for item in evidence if item.requirement == digest_key)
        try:
            # Both paths have already been checked by evaluate_files.
            actual = sha256((base / source.path).read_bytes()).hexdigest()
            declared = (base / digest.path).read_text(encoding="utf-8").strip()
        except OSError, UnicodeError:
            output["checks"].append(
                {"pair": [source_key, digest_key], "verified": False}
            )
            return output
        verified = actual == declared and actual == source.sha256_hex
        output["checks"].append(
            {"pair": [source_key, digest_key], "verified": verified}
        )
        if not verified:
            return output

    output["status"] = "complete"
    return output


def to_json(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, indent=2)

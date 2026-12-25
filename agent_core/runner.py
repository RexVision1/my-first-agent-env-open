"""Deterministic, read-only task evidence runner (not an AI model)."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from agent_core.contracts import Status, TaskContract
from agent_core.evidence import evaluate_files


def run_contract(contract_path: Path, root: Path) -> dict:
    """Validate a JSON contract and its file evidence without executing code."""
    raw = json.loads(contract_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) != {
        "task_id",
        "goal",
        "required_evidence",
        "files",
    }:
        raise ValueError(
            "Contract must contain task_id, goal, required_evidence, files"
        )
    requirements = raw["required_evidence"]
    files = raw["files"]
    if (
        not isinstance(raw["task_id"], str)
        or not isinstance(raw["goal"], str)
        or not isinstance(requirements, list)
        or not all(isinstance(item, str) for item in requirements)
        or not isinstance(files, dict)
        or not all(isinstance(k, str) and isinstance(v, str) for k, v in files.items())
    ):
        raise ValueError("Invalid contract field types")
    contract = TaskContract(raw["task_id"], raw["goal"], tuple(requirements))
    if set(files) != set(contract.required_evidence):
        raise ValueError("files must map exactly the required evidence names")
    if not root.is_dir():
        raise ValueError("Evidence root does not exist or is not a directory")
    status, results = evaluate_files(contract, root, files)
    return {
        "task_id": contract.task_id,
        "goal": contract.goal,
        "status": status.value,
        "evidence": [asdict(item) for item in results],
        "limitations": (
            "Checks file presence, nonblank bytes and SHA-256 only; "
            "does not establish factual correctness or source authenticity."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    try:
        report = run_contract(args.contract, args.root)
    except (OSError, ValueError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"Contract error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == Status.COMPLETE else 1


if __name__ == "__main__":
    raise SystemExit(main())

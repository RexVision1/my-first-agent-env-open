"""Visual CLI for two distinct contract-based trusted Mock tasks."""

from __future__ import annotations

import argparse
from pathlib import Path

from agent_core.contract_workflow import run_contract_workflow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Goal-to-Task Contract Demo")
    parser.add_argument("--goal", required=True, help="Use 相加/add or 相乘/multiply")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--max-attempts", type=int, default=2)
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--approve", action="store_true")
    flags.add_argument("--reject", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = run_contract_workflow(
            args.goal,
            args.root,
            approve=args.approve,
            reject=args.reject,
            interactive=not (args.approve or args.reject),
            max_attempts=args.max_attempts,
        )
    except (ValueError, OSError) as exc:
        print(f"BLOCKED: {type(exc).__name__}: {exc}")
        return 1
    print("=" * 64)
    print("GOAL → TASK CONTRACT → ARENA → APPROVAL → CODING → REVIEW → EVIDENCE")
    print("=" * 64)
    print("Goal:", args.goal)
    print("Task:", result["contract"]["task_id"])
    print("Module:", result["contract"]["module"])
    print("Function:", result["contract"]["function"])
    print("Arena winner:", result["arena"]["winner"]["author"])
    print("Approval:", result["approval"].upper())
    print("Coding calls:", result["coding_calls"])

    for attempt in result["attempts"]:
        reviewer_status = "PASS" if attempt["review_pass"] else "FAIL"
        ruff_status = "PASS" if attempt["ruff"]["pass"] else "FAIL"
        pytest_status = "PASS" if attempt["pytest"]["pass"] else "FAIL"

        print(
            f"Attempt {attempt['attempt']}: "
            f"Reviewer={reviewer_status} "
            f"Ruff={ruff_status} "
            f"pytest={pytest_status}"
        )

    print("Evidence Gate:", "PASS" if result["evidence_pass"] else "BLOCKED")
    print("Artifacts:", result["root"] or "NOT CREATED")
    print("FINAL RESULT:", result["status"])
    return (
        0
        if result["status"] == "COMPLETE"
        else 2
        if result["status"] == "REJECTED"
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())

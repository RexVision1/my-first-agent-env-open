"""Visual CLI for offline multi-file repair and tamper detection."""

from __future__ import annotations

import argparse
from pathlib import Path

from agent_core.evidence_integrity import verify_evidence
from agent_core.failure_classification import classify_evidence
from agent_core.multi_workflow import run_multi_workflow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-file mock agent demo")
    parser.add_argument("--goal", default="建立兩數相加的多檔案服務")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--max-attempts", type=int, default=2)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--approve", action="store_true")
    group.add_argument("--reject", action="store_true")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify existing sandbox without creating or changing files",
    )
    args = parser.parse_args(argv)
    if args.verify_only:
        result = verify_evidence(args.root)
        print("Evidence Integrity:", "PASS" if result.passed else "FAIL")
        print("Classification:", classify_evidence(result.findings))
        for finding in result.findings:
            print(" -", finding)
        return 0 if result.passed else 1
    result = run_multi_workflow(
        args.goal,
        args.root,
        approve=args.approve,
        reject=args.reject,
        interactive=not (args.approve or args.reject),
        max_attempts=args.max_attempts,
    )
    print("=" * 64)
    print("GOAL → MULTI-FILE CONTRACT → ARENA → APPROVAL → REPAIR → EVIDENCE")
    print("=" * 64)
    print("Goal:", args.goal)
    print("Task:", result["contract"]["task_id"])
    print("Artifacts:", result["root"] or "NOT CREATED")
    print("Coding calls:", result["coding_calls"])
    for attempt in result["attempts"]:
        reviewer = "PASS" if attempt["review_pass"] else "FAIL"
        ruff = "PASS" if attempt["ruff"]["pass"] else "FAIL"
        pytest = "PASS" if attempt["pytest"]["pass"] else "FAIL"
        print(
            f"Attempt {attempt['attempt']}: Reviewer={reviewer} "
            f"Ruff={ruff} pytest={pytest}"
        )
        print("  Reviewer detail:", attempt["review_message"])
        print("  Classification:", ", ".join(attempt["failure_classification"]))
    print("Evidence Gate:", "PASS" if result["evidence_pass"] else "BLOCKED")
    print("Evidence classification:", result["evidence_classification"])
    print("FINAL RESULT:", result["status"])
    return (
        0
        if result["status"] == "COMPLETE"
        else (2 if result["status"] == "REJECTED" else 1)
    )


if __name__ == "__main__":
    raise SystemExit(main())

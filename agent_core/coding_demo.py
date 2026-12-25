"""Visual offline Coding -> Reviewer -> Repair -> Verification demo."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from agent_core.approval import Approval, request_approval
from agent_core.coding_pipeline import run_pipeline


def section(title: str) -> None:
    print("\n" + "=" * 64)
    print(title)
    print("=" * 64)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline coding repair demo")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("mvp-sandbox-coding-001"),
    )
    parser.add_argument("--max-attempts", type=int, default=2)

    approval_flags = parser.add_mutually_exclusive_group()
    approval_flags.add_argument("--approve", action="store_true")
    approval_flags.add_argument("--reject", action="store_true")
    args = parser.parse_args(argv)

    section("[Step 1] Coding Goal")
    print("Goal: Implement calculator.add(a, b)")
    print("Coding Agent: MOCK")
    print("Reviewer Agent: MOCK")
    print("Maximum attempts:", args.max_attempts)

    section("[Step 2] Human Approval Gate")
    approval = request_approval(
        approve=args.approve,
        reject=args.reject,
    )
    print("Approval:", approval.value.upper())

    if approval != Approval.APPROVED:
        print("Sandbox: NOT CREATED")
        section("FINAL RESULT")
        print("REJECTED")
        return 2

    section("[Step 3] Coding / Review / Repair")
    try:
        result = run_pipeline(args.root, args.max_attempts)
    except (ValueError, OSError) as exc:
        print(f"BLOCKED: {type(exc).__name__}: {exc}")
        return 1

    for attempt in result["attempts"]:
        section(f"Attempt {attempt.attempt}")
        print(
            "Coding:",
            "intentional subtraction bug"
            if attempt.attempt == 1
            else "repaired addition",
        )
        print("Reviewer:", "PASS" if attempt.review_pass else "FAIL")
        print("Reviewer details:", attempt.review_message)
        print("Ruff:", "PASS" if attempt.ruff_pass else "FAIL")
        print("pytest:", "PASS" if attempt.pytest_pass else "FAIL")
        print("Attempt result:", "PASS" if attempt.passed else "FAIL")
        if not attempt.passed:
            print("Verification output:")
            print(attempt.pytest_output[-1500:])

    section("[Step 4] Evidence Gate")
    for filename, digest in result["hashes"].items():
        print(f"{filename}: {digest}")

    print(
        "SHA-256 verification:",
        "PASS" if result["evidence_pass"] else "FAIL",
    )

    section("FINAL RESULT")
    print(result["status"])
    print("Attempts used:", len(result["attempts"]))
    print("Artifacts:", result["root"])
    return 0 if result["status"] == "COMPLETE" else 1


if __name__ == "__main__":
    sys.exit(main())

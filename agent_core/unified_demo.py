"""Visual entry point for the unified offline Agent workflow."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from agent_core.unified import run_unified


def section(name: str) -> None:
    print("\n" + "=" * 64)
    print(name)
    print("=" * 64)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Unified Agent Workflow")
    parser.add_argument(
        "--goal",
        default="設計一個可驗證的 AI Agent MVP",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("mvp-sandbox-unified-001"),
    )
    parser.add_argument("--max-attempts", type=int, default=2)

    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--approve", action="store_true")
    flags.add_argument("--reject", action="store_true")

    args = parser.parse_args(argv)

    section("[Step 1] Goal")
    print("Goal:", args.goal)
    print("Mode: OFFLINE / TRUSTED MOCK")

    try:
        result = run_unified(
            args.goal,
            args.root,
            approve=args.approve,
            reject=args.reject,
            max_attempts=args.max_attempts,
        )
    except (ValueError, OSError) as exc:
        section("FINAL RESULT")
        print("BLOCKED:", type(exc).__name__, str(exc))
        return 1

    section("[Step 2] Architect A/B + Arena")
    for proposal in result.decision.proposals:
        print(f"{proposal.author}: {proposal.title}")

    for review in result.decision.reviews:
        print(f"{review.reviewer} reviews {review.target}: {review.score}/100")

    print("Selected:", result.decision.winner.author)
    print("Winner proposal:", result.decision.winner.title)

    section("[Step 3] Human Approval Gate")
    print("Approval:", result.approval.upper())

    if result.status == "REJECTED":
        print("Coding Agent calls:", result.coding_calls)
        print("Sandbox: NOT CREATED")
        print("Evidence Gate: BLOCKED")
        section("FINAL RESULT")
        print("REJECTED")
        return 2

    section("[Step 4] Coding Agent Handoff")
    print("Proposal author:", result.decision.winner.author)
    print("Proposal title:", result.decision.winner.title)
    print("Coding Agent calls:", result.coding_calls)

    section("[Step 5] Reviewer + Repair + Ruff / pytest")
    print("Attempts used:", result.attempts)

    if result.root is not None:
        import json

        manifest = json.loads(
            (Path(result.root) / "unified-manifest.json").read_text(encoding="utf-8")
        )
        for attempt in manifest["repair"]["attempts"]:
            print(f"\nAttempt {attempt['attempt']}")
            print("Reviewer:", "PASS" if attempt["review_pass"] else "FAIL")
            print("Ruff:", "PASS" if attempt["ruff_pass"] else "FAIL")
            print("pytest:", "PASS" if attempt["pytest_pass"] else "FAIL")
            print("Result:", "PASS" if attempt["passed"] else "FAIL")

    section("[Step 6] Unified Evidence Gate")
    print("Manifest:", result.root)
    print("SHA-256:", "PASS" if result.evidence_pass else "BLOCKED")
    print("Evidence Gate:", "PASS" if result.evidence_pass else "BLOCKED")

    section("FINAL RESULT")
    print(result.status)
    return 0 if result.status == "COMPLETE" else 1


if __name__ == "__main__":
    sys.exit(main())

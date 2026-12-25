"""Offline two-agent collaboration and approval-gated execution demo."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from agent_core.approval import Approval, request_approval
from agent_core.collaboration import (
    MockArchitect,
    run_arena,
)
from agent_core.mvp import validate_sandbox_root
from agent_core.planner import MockPlanner, execute_prompt

DEFAULT_GOAL = "設計一個可驗證的 AI Agent MVP"


def section(title: str) -> None:
    print("\n" + "=" * 64)
    print(title)
    print("=" * 64)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Offline Architect -> Arena -> Approval demo"
    )
    parser.add_argument("--goal", default=DEFAULT_GOAL)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("mvp-sandbox-collaboration"),
    )
    approval_flags = parser.add_mutually_exclusive_group()
    approval_flags.add_argument("--approve", action="store_true")
    approval_flags.add_argument("--reject", action="store_true")
    args = parser.parse_args(argv)

    try:
        section("[Step 1] Development Goal")
        print(f"Goal: {args.goal}")
        print("Agents: Mock Architect A + Mock Architect B")
        print("Network: OFFLINE")

        # Validate the path before approval, without creating it.
        root = validate_sandbox_root(args.root, Path.cwd())
        print(f"Sandbox boundary: PASS ({root})")

        section("[Step 2] Architect Proposals")
        agents = (
            MockArchitect("Architect A", "concise"),
            MockArchitect("Architect B", "verification"),
        )
        decision = run_arena(args.goal, agents)

        for proposal in decision.proposals:
            print(f"\n{proposal.author}: {proposal.title}")
            print(f"Approach: {proposal.approach}")

        section("[Step 3] Arena Cross-Review")
        for review in decision.reviews:
            print(f"{review.reviewer} reviews {review.target}: {review.score}/100")
            print(f"  Strengths: {review.strengths}")
            print(f"  Risks: {review.risks}")

        print(f"\nSelected: {decision.winner.author}")
        print(f"Plan: {decision.winner.title}")

        section("[Step 4] Approval Gate")
        approval = request_approval(
            approve=args.approve,
            reject=args.reject,
            interactive=True,
        )

        print(f"Approval: {approval.value.upper()}")

        if approval != Approval.APPROVED:
            print("Engine: NOT EXECUTED")
            print("Sandbox: NOT CREATED")
            section("FINAL RESULT")
            print("REJECTED")
            return 2

        # Fail closed: do not overwrite previous demo artifacts.
        if root.exists():
            raise ValueError("Sandbox already exists; choose a fresh --root")

        section("[Step 5] Structured Execution Plan")
        prompt = MockPlanner.PREFIX + decision.winner.report_content
        planner = MockPlanner()
        task = planner.plan(prompt)

        plan_json = {
            "steps": [
                {
                    "id": step.step_id,
                    "tool": step.tool,
                    "arguments": step.arguments or {},
                    "depends_on": list(step.depends_on),
                }
                for step in task.steps
            ]
        }
        print(json.dumps(plan_json, ensure_ascii=False, indent=2))

        section("[Step 6] Engine & Evidence Gate")
        result = execute_prompt(prompt, root, planner=planner)

        for step in result.get("steps", []):
            print(f"{step['step_id']} [{step['tool']}]: {step['status']}")

        if result.get("status") != "complete":
            print("Evidence Gate: FAIL")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 1

        report = root / "output" / "engine-report.txt"
        digest = root / "output" / "engine-report.sha256"

        report_bytes = report.read_bytes()
        actual_hash = hashlib.sha256(report_bytes).hexdigest()
        saved_hash = digest.read_text(encoding="utf-8").strip()

        evidence = result.get("evidence", [])
        checks = result.get("checks", [])

        passed = (
            actual_hash == saved_hash
            and bool(evidence)
            and all(e.get("verified") is True for e in evidence)
            and bool(checks)
            and all(c.get("verified") is True for c in checks)
        )

        print("\nReport:")
        print(report_bytes.decode("utf-8"))
        print(f"\nCalculated SHA-256: {actual_hash}")
        print(f"Recorded SHA-256:   {saved_hash}")
        print(
            "SHA-256 comparison: " + ("PASS" if actual_hash == saved_hash else "FAIL")
        )
        print("Evidence Gate: " + ("PASS" if passed else "FAIL"))

        section("FINAL RESULT")
        print("COMPLETE" if passed else "BLOCKED")
        print(f"Selected Architect: {decision.winner.author}")
        print(f"Artifacts: {root / 'output'}")
        return 0 if passed else 1

    except (ValueError, OSError, UnicodeError) as exc:
        print(f"\nBLOCKED: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

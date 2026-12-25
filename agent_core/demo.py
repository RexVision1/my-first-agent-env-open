"""One-command, offline Mock Agent end-to-end demonstration."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from agent_core.mvp import validate_sandbox_root
from agent_core.planner import MockPlanner, execute_prompt

DEFAULT_GOAL = "建立驗證報告：Mock Agent End-to-End Demo"


def show(title: str) -> None:
    print(f"\n{'=' * 64}")
    print(title)
    print("=" * 64)


def as_json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline Mock Agent E2E demo")
    parser.add_argument(
        "--goal",
        default=DEFAULT_GOAL,
        help="Goal accepted by MockPlanner",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("mvp-sandbox"),
    )
    args = parser.parse_args()

    show("[Step 1] Goal Input")
    print(f"Goal: {args.goal}")
    print("Provider: MOCK (offline, no API key)")
    print("LLM network calls: NONE")

    show("[Step 2] Structured Plan")

    try:
        planner = MockPlanner()
        task = planner.plan(args.goal)

        plan = {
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

        as_json(plan)

        show("[Step 3] Preflight & Sandbox")

        workspace = Path.cwd()
        root = validate_sandbox_root(args.root, workspace)

        print(f"Workspace: {workspace}")
        print(f"Sandbox:   {root}")
        print("Sandbox boundary: PASS")

        # A fresh sandbox avoids overwriting existing evidence.
        if root.exists():
            raise ValueError(
                "Demo sandbox already exists. "
                "Choose another --root to preserve existing files."
            )

        print("Preflight: delegated to existing Agent Engine")
        result = execute_prompt(args.goal, root, planner=planner)

        for step in result.get("steps", []):
            print(f"  {step['step_id']} [{step['tool']}]: {step['status']}")

        show("[Step 4] Evidence Gate")

        report = root / "output" / "engine-report.txt"
        digest_file = root / "output" / "engine-report.sha256"

        if result.get("status") != "complete":
            print("Evidence Gate: FAIL")
            as_json(result)
            return 1

        report_bytes = report.read_bytes()
        report_content = report_bytes.decode("utf-8")
        calculated = hashlib.sha256(report_bytes).hexdigest()
        recorded = digest_file.read_text(encoding="utf-8").strip()

        print("Report content:")
        print(report_content)
        print(f"Calculated SHA-256: {calculated}")
        print(f"Recorded SHA-256:   {recorded}")

        evidence_ok = all(
            item.get("verified") is True for item in result.get("evidence", [])
        )
        checks_ok = all(
            item.get("verified") is True for item in result.get("checks", [])
        )

        passed = (
            calculated == recorded
            and evidence_ok
            and checks_ok
            and bool(result.get("evidence"))
            and bool(result.get("checks"))
        )

        print("SHA-256 comparison: " + ("PASS" if calculated == recorded else "FAIL"))
        print("Evidence Gate: " + ("PASS" if passed else "FAIL"))

        show("FINAL RESULT")
        print("COMPLETE" if passed else "BLOCKED")
        print(f"Artifacts: {root / 'output'}")
        return 0 if passed else 1

    except (ValueError, OSError, UnicodeError) as exc:
        print(f"\nBLOCKED: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

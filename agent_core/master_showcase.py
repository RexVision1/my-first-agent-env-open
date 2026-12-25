"""Offline, reproducible four-scenario demonstration of the trusted mock agent."""

from __future__ import annotations

import argparse
import uuid
from pathlib import Path

from agent_core.evidence_integrity import verify_evidence
from agent_core.failure_classification import classify_evidence
from agent_core.multi_workflow import run_multi_workflow

SCENARIOS = ("pass", "reject", "repair", "tamper")


def run_showcase(base: Path, scenario: str = "all") -> bool:
    """Create fresh unique sandboxes; preserve all evidence for inspection."""
    if scenario not in (*SCENARIOS, "all"):
        raise ValueError("Unknown scenario")
    base.mkdir(parents=True, exist_ok=True)
    selected = SCENARIOS if scenario == "all" else (scenario,)
    results: list[bool] = []
    for name in selected:
        root = base / f"showcase-{name}-{uuid.uuid4().hex[:12]}"
        if name == "reject":
            outcome = run_multi_workflow("兩數相加", root, reject=True)
            passed = (
                outcome["status"] == "REJECTED"
                and outcome["coding_calls"] == 0
                and not root.exists()
            )
            detail = "no coding calls, no sandbox"
        elif name == "repair":
            outcome = run_multi_workflow("兩數相加", root, approve=True)
            attempts = outcome["attempts"]
            passed = (
                outcome["status"] == "COMPLETE"
                and len(attempts) == 2
                and not attempts[0]["passed"]
                and attempts[1]["passed"]
                and verify_evidence(root).passed
            )
            detail = (
                (
                    "attempt1="
                    + ",".join(attempts[0]["failure_classification"])
                    + "; attempt2="
                    + ",".join(attempts[1]["failure_classification"])
                )
                if attempts
                else "no attempts"
            )
        elif name == "pass":
            outcome = run_multi_workflow("兩數相乘", root, approve=True)
            verified = verify_evidence(root)
            passed = outcome["status"] == "COMPLETE" and verified.passed
            detail = "integrity=" + classify_evidence(verified.findings)
        else:
            outcome = run_multi_workflow("兩數相加", root, approve=True)
            original_ok = verify_evidence(root).passed
            target = root / "service_add.py"
            if outcome["status"] == "COMPLETE" and original_ok and target.is_file():
                target.write_bytes(target.read_bytes() + b"\n# SHOWCASE_TAMPERED\n")
            verified = verify_evidence(root)
            passed = (
                original_ok
                and not verified.passed
                and classify_evidence(verified.findings) == "EVIDENCE_TAMPERED"
            )
            detail = "integrity=" + classify_evidence(verified.findings)
        results.append(passed)
        print(f"[{name.upper()}] {'PASS' if passed else 'FAIL'} | {detail}")
        print(f"  Evidence path: {root if root.exists() else '(not created)'}")
    print(f"MASTER SHOWCASE: {'PASS' if all(results) else 'FAIL'}")
    return all(results)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Trusted offline agent final showcase")
    parser.add_argument("--scenario", choices=("all", *SCENARIOS), default="all")
    parser.add_argument("--output", type=Path, default=Path("showcase-artifacts"))
    args = parser.parse_args(argv)
    return 0 if run_showcase(args.output, args.scenario) else 1


if __name__ == "__main__":
    raise SystemExit(main())

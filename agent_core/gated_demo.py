"""Portable, offline evidence-gated execution demonstration."""

from __future__ import annotations

import argparse
from pathlib import Path

from agent_core.contracts import TaskContract
from agent_core.engine import Step
from agent_core.engine_demo import write_digest, write_report
from agent_core.gated import run_gated, to_json


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--content", required=True)
    args = parser.parse_args()
    result = run_gated(
        (
            Step("report", "write_report", arguments={"content": args.content}),
            Step("digest", "write_digest", depends_on=("report",)),
        ),
        args.root,
        {"write_report": write_report, "write_digest": write_digest},
        TaskContract("gated-demo", "Create and verify report", ("report", "digest")),
        {"report": "output/engine-report.txt", "digest": "output/engine-report.sha256"},
        (("report", "digest"),),
    )
    print(to_json(result))
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())

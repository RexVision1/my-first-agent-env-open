"""Offline mock agent: deterministic plan, allowlisted file tool, verification."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from agent_core.contracts import TaskContract
from agent_core.evidence import evaluate_files

OUTPUT = Path("output/mock-agent-report.txt")
PREFIX = "建立報告："


def plan(prompt: str) -> str:
    """Recognize one explicit task shape; no model or semantic reasoning."""
    if not prompt.startswith(PREFIX):
        raise ValueError(f"Unsupported mock task; use {PREFIX}<content>")
    content = prompt[len(PREFIX) :].strip()
    if not content or len(content) > 2000:
        raise ValueError("Report content must contain 1 to 2000 characters")
    return content


def execute(prompt: str, root: Path) -> dict:
    """Create one fixed output, then verify it with the existing validator."""
    content = plan(prompt)  # Reject unsupported tasks before filesystem changes.
    base = root.resolve()
    if not base.is_dir():
        raise ValueError("Project root must be an existing directory")
    target = base / OUTPUT
    folder = target.parent
    if folder.is_symlink() or target.is_symlink():
        raise ValueError("Symlink output path is not allowed")
    if target.exists():
        raise ValueError("Output already exists; refusing to overwrite")
    folder.mkdir(exist_ok=True)
    if folder.resolve() != (base / "output"):
        raise ValueError("Output directory is not within the expected root")
    # Exclusive create avoids overwriting a file created by another process.
    with target.open("x", encoding="utf-8") as stream:
        stream.write(content + "\n")
    contract = TaskContract("mock-001", "Create a local report", ("report",))
    status, results = evaluate_files(contract, base, {"report": OUTPUT.as_posix()})
    return {
        "task_id": contract.task_id,
        "status": status.value,
        "planner": "offline-mock",
        "tool": "write_fixed_report",
        "evidence": [asdict(item) for item in results],
        "limitations": "File checks do not verify factual correctness or authenticity.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    try:
        report = execute(args.prompt, args.root)
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())

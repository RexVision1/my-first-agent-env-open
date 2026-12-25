"""Offline demo using only explicitly registered, fixed-path tools."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from agent_core.contracts import Status, TaskContract
from agent_core.engine import Step, StepStatus, report, run_plan
from agent_core.evidence import evaluate_files


def _safe_output(root: Path, filename: str) -> Path:
    """Refuse pre-existing symlinks and any output escaping the chosen root."""
    base = root.resolve(strict=True)
    output = base / "output"
    target = output / filename
    if not output.resolve().is_relative_to(base):
        raise ValueError("Output directory escapes sandbox")
    if not target.resolve().is_relative_to(base):
        raise ValueError("Output target escapes sandbox")
    if output.is_symlink() or target.is_symlink():
        raise ValueError("Symlink output is not allowed")
    return target


def write_report(root: Path, arguments: dict[str, str]) -> None:
    if set(arguments) != {"content"} or not isinstance(arguments["content"], str):
        raise ValueError("Invalid report arguments")
    if not 1 <= len(arguments["content"]) <= 2000 or "\x00" in arguments["content"]:
        raise ValueError("Invalid report content")
    target = _safe_output(root, "engine-report.txt")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as stream:
        stream.write(arguments["content"] + "\n")


def write_digest(root: Path, arguments: dict[str, str]) -> None:
    if arguments:
        raise ValueError("Digest tool takes no arguments")
    source = _safe_output(root, "engine-report.txt")
    target = _safe_output(root, "engine-report.sha256")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    with target.open("x", encoding="utf-8") as stream:
        stream.write(digest + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--content", required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    steps = (
        Step("report", "write_report", arguments={"content": args.content}),
        Step("digest", "write_digest", depends_on=("report",)),
    )
    status, trace = run_plan(
        steps, root, {"write_report": write_report, "write_digest": write_digest}
    )
    if status == StepStatus.COMPLETE:
        contract = TaskContract(
            "engine-demo", "Write report and digest", ("report", "digest")
        )
        file_status, _ = evaluate_files(
            contract,
            root,
            {
                "report": "output/engine-report.txt",
                "digest": "output/engine-report.sha256",
            },
        )
        if file_status != Status.COMPLETE:
            status = StepStatus.BLOCKED
        else:
            source = (root / "output" / "engine-report.txt").read_bytes()
            digest = (
                (root / "output" / "engine-report.sha256")
                .read_text(encoding="utf-8")
                .strip()
            )
            if hashlib.sha256(source).hexdigest() != digest:
                status = StepStatus.BLOCKED
    print(report(status, trace))
    return 0 if status == StepStatus.COMPLETE else 1


if __name__ == "__main__":
    raise SystemExit(main())

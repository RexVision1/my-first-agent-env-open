"""Two-step, offline, allowlisted workflow for Windows and macOS."""

import argparse
import json
import sys
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from agent_core.contracts import TaskContract
from agent_core.evidence import evaluate_files

PREFIX = "建立雙步驟報告："
REPORT = Path("output/workflow-report.txt")
MANIFEST = Path("output/workflow-manifest.json")


def execute(prompt: str, root: Path) -> dict:
    """Write a report and its hash manifest, then verify both local files."""
    if not prompt.startswith(PREFIX):
        raise ValueError(f"Unsupported task; use {PREFIX}<content>")
    content = prompt[len(PREFIX) :].strip()
    if not content or len(content) > 2000:
        raise ValueError("Content must contain 1 to 2000 characters")
    base = root.resolve(strict=True)
    if not base.is_dir():
        raise ValueError("Root must be a directory")
    folder = base / "output"
    if folder.is_symlink() or any((base / p).is_symlink() for p in (REPORT, MANIFEST)):
        raise ValueError("Symlink output paths are not allowed")
    if any((base / p).exists() for p in (REPORT, MANIFEST)):
        raise ValueError("Output already exists; refusing to overwrite")
    folder.mkdir(exist_ok=True)
    if folder.resolve() != folder:
        raise ValueError("Output directory escapes project root")

    report_bytes = (content + "\n").encode("utf-8")
    steps = []
    with (base / REPORT).open("xb") as stream:
        stream.write(report_bytes)
    steps.append({"tool": "write_report", "status": "complete"})

    digest = sha256(report_bytes).hexdigest()
    manifest = {"report": REPORT.as_posix(), "sha256": digest}
    try:
        with (base / MANIFEST).open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except OSError:
        # Never claim completion after a partial write.
        raise
    steps.append({"tool": "write_manifest", "status": "complete"})

    contract = TaskContract(
        "workflow-001", "Create report and manifest", ("report", "manifest")
    )
    status, results = evaluate_files(
        contract,
        base,
        {"report": REPORT.as_posix(), "manifest": MANIFEST.as_posix()},
    )
    # Check that the manifest actually describes the bytes on disk.
    if status.value == "complete":
        current = sha256((base / REPORT).read_bytes()).hexdigest()
        if (
            json.loads((base / MANIFEST).read_text(encoding="utf-8"))["sha256"]
            != current
        ):
            status_value = "blocked"
        else:
            status_value = "complete"
    else:
        status_value = "blocked"
    return {
        "task_id": contract.task_id,
        "status": status_value,
        "planner": "offline-mock",
        "steps": steps,
        "evidence": [asdict(item) for item in results],
        "limitations": "Checks local file bytes and hashes, not factual correctness.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    try:
        result = execute(args.prompt, args.root)
    except (OSError, ValueError, RuntimeError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())

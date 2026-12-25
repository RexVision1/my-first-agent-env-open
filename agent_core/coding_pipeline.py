"""Bounded offline coding, review, verification, and repair pipeline."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from agent_core.coding_agents import MockCodingAgent, MockReviewerAgent

TEST_SOURCE = (
    "import importlib.util\n"
    "from pathlib import Path\n\n\n"
    "def test_add():\n"
    "    path = Path(__file__).with_name('calculator.py')\n"
    "    spec = importlib.util.spec_from_file_location('calculator', path)\n"
    "    assert spec is not None and spec.loader is not None\n"
    "    module = importlib.util.module_from_spec(spec)\n"
    "    spec.loader.exec_module(module)\n"
    "    assert module.add(2, 3) == 5\n"
    "    assert module.add(-2, 2) == 0\n"
)

MAX_ATTEMPTS = 2
TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class AttemptResult:
    attempt: int
    review_pass: bool
    review_message: str
    ruff_pass: bool
    pytest_pass: bool
    pytest_output: str

    @property
    def passed(self) -> bool:
        return self.review_pass and self.ruff_pass and self.pytest_pass


def sandbox_path(root: Path) -> Path:
    workspace = Path.cwd().resolve()
    target = root.resolve()

    if target == workspace or workspace not in target.parents:
        raise ValueError("Sandbox must be a child of the workspace")

    if target.exists() or target.is_symlink():
        raise ValueError("Sandbox already exists; choose a fresh --root")

    return target


def run_tool(root: Path, module: str, *args: str) -> subprocess.CompletedProcess[str]:
    if module not in {"ruff", "pytest"}:
        raise ValueError("Verification tool not allowed")

    env = os.environ.copy()
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    return subprocess.run(
        [sys.executable, "-I", "-m", module, *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT_SECONDS,
        shell=False,
        check=False,
    )


def run_pipeline(
    root: Path,
    max_attempts: int = MAX_ATTEMPTS,
    *,
    coder: MockCodingAgent | None = None,
) -> dict:
    if not 1 <= max_attempts <= 3:
        raise ValueError("max_attempts must be between 1 and 3")

    root = sandbox_path(root)
    if coder is None:
        coder = MockCodingAgent()
    reviewer = MockReviewerAgent()

    # Verify the known Mock source before any execution.
    trusted_mock = MockCodingAgent()
    allowed_sources = {
        trusted_mock.generate(1),
        trusted_mock.generate(2),
    }

    root.mkdir(parents=True, exist_ok=False)
    source_file = root / "calculator.py"
    test_file = root / "test_calculator.py"
    test_file.write_text(TEST_SOURCE, encoding="utf-8", newline="\n")

    history: list[AttemptResult] = []
    success = False

    for attempt in range(1, max_attempts + 1):
        source = coder.generate(attempt)

        if source not in allowed_sources:
            raise ValueError("Untrusted source is not allowed in Mock mode")

        source_file.write_text(source, encoding="utf-8", newline="\n")
        review_pass, review_message = reviewer.review(source)

        try:
            ruff = run_tool(
                root,
                "ruff",
                "check",
                "--no-cache",
                "calculator.py",
                "test_calculator.py",
            )
            pytest = run_tool(
                root,
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "test_calculator.py",
            )
            ruff_pass = ruff.returncode == 0
            pytest_pass = pytest.returncode == 0
            pytest_output = (pytest.stdout + pytest.stderr)[-4000:]
        except subprocess.TimeoutExpired:
            ruff_pass = False
            pytest_pass = False
            pytest_output = "Verification timed out"

        outcome = AttemptResult(
            attempt=attempt,
            review_pass=review_pass,
            review_message=review_message,
            ruff_pass=ruff_pass,
            pytest_pass=pytest_pass,
            pytest_output=pytest_output,
        )
        history.append(outcome)

        if outcome.passed:
            success = True
            break

    # Evidence is written only after the attempt history is finalized.
    report = {
        "status": "COMPLETE" if success else "BLOCKED",
        "attempts": [asdict(item) | {"passed": item.passed} for item in history],
        "artifact": "calculator.py",
        "max_attempts": max_attempts,
    }
    report_file = root / "verification-report.json"
    report_file.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    # Hash the final source and the verification report.
    hashes = {
        name: hashlib.sha256((root / name).read_bytes()).hexdigest()
        for name in ("calculator.py", "verification-report.json")
    }
    hash_file = root / "sha256.json"
    hash_file.write_text(
        json.dumps(hashes, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    # Re-read actual files instead of trusting in-memory values.
    saved_hashes = json.loads(hash_file.read_text(encoding="utf-8"))
    evidence_pass = all(
        hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
        for name, digest in saved_hashes.items()
    )

    return {
        "status": report["status"] if evidence_pass else "BLOCKED",
        "attempts": history,
        "evidence_pass": evidence_pass,
        "hashes": hashes,
        "root": str(root),
    }

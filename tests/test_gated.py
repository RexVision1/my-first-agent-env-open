from hashlib import sha256
from pathlib import Path

from agent_core.contracts import TaskContract
from agent_core.engine import Step
from agent_core.gated import run_gated

CONTRACT = TaskContract("t", "verify", ("report", "digest"))
PATHS = {"report": "report.txt", "digest": "report.sha256"}
STEPS = (Step("write", "write"),)


def good_tool(root: Path, arguments: dict[str, str]) -> None:
    data = b"real report"
    (root / "report.txt").write_bytes(data)
    (root / "report.sha256").write_text(sha256(data).hexdigest(), encoding="utf-8")


def test_complete_with_verified_digest(tmp_path: Path):
    result = run_gated(
        STEPS, tmp_path, {"write": good_tool}, CONTRACT, PATHS, (("report", "digest"),)
    )
    assert result["status"] == "complete"
    assert result["checks"][0]["verified"]


def test_tool_return_without_files_is_blocked(tmp_path: Path):
    result = run_gated(
        STEPS, tmp_path, {"write": lambda root, args: None}, CONTRACT, PATHS
    )
    assert result["execution_status"] == "complete"
    assert result["status"] == "blocked"


def test_mismatched_digest_is_blocked(tmp_path: Path):
    def corrupt(root: Path, arguments: dict[str, str]) -> None:
        good_tool(root, arguments)
        (root / "report.sha256").write_text("wrong", encoding="utf-8")

    result = run_gated(
        STEPS, tmp_path, {"write": corrupt}, CONTRACT, PATHS, (("report", "digest"),)
    )
    assert result["status"] == "blocked"
    assert not result["checks"][0]["verified"]


def test_unknown_tool_is_blocked(tmp_path: Path):
    result = run_gated((Step("x", "delete_all"),), tmp_path, {}, CONTRACT, PATHS)
    assert result["status"] == "blocked"
    assert result["evidence"] == []


def test_tool_failure_is_blocked(tmp_path: Path):
    def fail(root: Path, arguments: dict[str, str]) -> None:
        raise RuntimeError("failure")

    result = run_gated(STEPS, tmp_path, {"write": fail}, CONTRACT, PATHS)
    assert result["status"] == "blocked"


def test_missing_digest_requirement_is_blocked(tmp_path: Path):
    result = run_gated(
        STEPS, tmp_path, {"write": good_tool}, CONTRACT, PATHS, (("report", "unknown"),)
    )
    assert result["status"] == "blocked"

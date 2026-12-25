from hashlib import sha256
from pathlib import Path

import pytest

from agent_core.contracts import Status, TaskContract
from agent_core.evidence import evaluate_files, validate_file


def test_valid_file_has_sha256(tmp_path: Path):
    output = tmp_path / "report.txt"
    output.write_text("verified content", encoding="utf-8")
    result = validate_file(tmp_path, "report", "report.txt")
    assert result.verified
    assert result.sha256_hex == sha256(b"verified content").hexdigest()


@pytest.mark.parametrize(
    "path", ["missing.txt", "", "../outside.txt", str(Path.cwd().anchor / "outside.txt")]
)
def test_missing_or_unsafe_file_is_blocked(tmp_path: Path, path: str):
    assert not validate_file(tmp_path, "report", path).verified


def test_blank_file_is_blocked(tmp_path: Path):
    (tmp_path / "empty.txt").write_text("  \n\t", encoding="utf-8")
    assert not validate_file(tmp_path, "report", "empty.txt").verified


def test_directory_is_not_file(tmp_path: Path):
    (tmp_path / "folder").mkdir()
    assert not validate_file(tmp_path, "report", "folder").verified


def test_completion_requires_all_real_files(tmp_path: Path):
    (tmp_path / "report.txt").write_text("result", encoding="utf-8")
    task = TaskContract("t-2", "Check outputs", ("report", "log"))
    status, results = evaluate_files(
        task, tmp_path, {"report": "report.txt", "log": "log.txt"}
    )
    assert status == Status.BLOCKED
    assert not results[1].verified
    (tmp_path / "log.txt").write_text("test passed", encoding="utf-8")
    status, results = evaluate_files(
        task, tmp_path, {"report": "report.txt", "log": "log.txt"}
    )
    assert status == Status.COMPLETE
    assert all(item.sha256_hex for item in results)


def test_symlink_escape_is_blocked(tmp_path: Path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    link = root / "link.txt"
    try:
        link.symlink_to(outside)
    except OSError, NotImplementedError:
        pytest.skip("Symlinks unavailable in this environment")
    assert not validate_file(root, "report", "link.txt").verified

import json
from pathlib import Path

import pytest

from agent_core.runner import main, run_contract


def write_contract(path: Path, files: dict[str, str]) -> Path:
    path.write_text(
        json.dumps(
            {
                "task_id": "task-001",
                "goal": "Verify generated outputs",
                "required_evidence": ["report", "log"],
                "files": files,
            }
        ),
        encoding="utf-8",
    )
    return path


def test_complete_and_hashes(tmp_path: Path):
    (tmp_path / "report.txt").write_text("report", encoding="utf-8")
    (tmp_path / "log.txt").write_text("passed", encoding="utf-8")
    path = write_contract(
        tmp_path / "contract.json", {"report": "report.txt", "log": "log.txt"}
    )
    report = run_contract(path, tmp_path)
    assert report["status"] == "complete"
    assert all(len(item["sha256_hex"]) == 64 for item in report["evidence"])


def test_missing_file_blocks_and_nonzero_exit(tmp_path: Path, capsys):
    path = write_contract(
        tmp_path / "contract.json", {"report": "missing.txt", "log": "also.txt"}
    )
    assert main(["--contract", str(path), "--root", str(tmp_path)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "blocked"


@pytest.mark.parametrize("unsafe", ["../outside.txt", str(Path.cwd().anchor / "outside.txt"), ""])
def test_unsafe_path_blocks(tmp_path: Path, unsafe: str):
    path = write_contract(
        tmp_path / "contract.json", {"report": unsafe, "log": "missing.txt"}
    )
    assert run_contract(path, tmp_path)["status"] == "blocked"


def test_invalid_contract_returns_error(tmp_path: Path, capsys):
    path = tmp_path / "contract.json"
    path.write_text("{}", encoding="utf-8")
    assert main(["--contract", str(path), "--root", str(tmp_path)]) == 2
    assert "Contract error" in capsys.readouterr().err


def test_no_command_execution(tmp_path: Path):
    path = write_contract(
        tmp_path / "contract.json", {"report": "report.txt", "log": "log.txt"}
    )
    report = run_contract(path, tmp_path)
    assert report["status"] == "blocked"
    assert not (tmp_path / "report.txt").exists()

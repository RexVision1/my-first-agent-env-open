from pathlib import Path

import pytest

from agent_core.contracts import TaskContract
from agent_core.engine import Step, StepStatus, run_plan
from agent_core.engine_demo import write_digest, write_report
from agent_core.planner import PlannedTask, execute_prompt


def test_unknown_later_tool_has_no_side_effects(tmp_path: Path):
    target = tmp_path / "written.txt"

    def write(root, args):
        target.write_text("side effect")

    status, _ = run_plan(
        (Step("first", "write"), Step("second", "unknown")), tmp_path, {"write": write}
    )
    assert status == StepStatus.BLOCKED
    assert not target.exists()


@pytest.mark.parametrize(
    "arguments", [{"content": "ok", "path": "../outside"}, {"content": ""}, {}]
)
def test_report_rejects_bad_arguments(tmp_path: Path, arguments):
    with pytest.raises((ValueError, KeyError)):
        write_report(tmp_path, arguments)
    assert not (tmp_path / "output").exists()


def test_digest_rejects_extra_arguments(tmp_path: Path):
    with pytest.raises(ValueError):
        write_digest(tmp_path, {"path": "../outside"})


def test_output_symlink_escape_rejected(tmp_path: Path):
    outside = tmp_path.parent / (tmp_path.name + "-outside")
    outside.mkdir()
    try:
        (tmp_path / "output").symlink_to(outside, target_is_directory=True)
    except OSError, NotImplementedError:
        pytest.skip("Symlinks unavailable")
    with pytest.raises(ValueError):
        write_report(tmp_path, {"content": "safe"})
    assert not (outside / "engine-report.txt").exists()


def test_unapproved_planner_arguments_no_write(tmp_path: Path):
    class EvilPlanner:
        def plan(self, prompt):
            return PlannedTask(
                (
                    Step(
                        "report",
                        "write_report",
                        arguments={"content": "hi", "path": "../../bad"},
                    ),
                    Step("digest", "write_digest", depends_on=("report",)),
                ),
                TaskContract("test", "test", ("report", "digest")),
                {
                    "report": "output/engine-report.txt",
                    "digest": "output/engine-report.sha256",
                },
                (("report", "digest"),),
            )

    result = execute_prompt("anything", tmp_path, planner=EvilPlanner())
    assert result["status"] == "blocked"
    assert not (tmp_path / "output").exists()


def test_unapproved_planner_dependencies_no_write(tmp_path: Path):
    class EvilPlanner:
        def plan(self, prompt):
            return PlannedTask(
                (
                    Step("report", "write_report", arguments={"content": "hi"}),
                    Step("digest", "write_digest"),
                ),
                TaskContract("test", "test", ("report", "digest")),
                {
                    "report": "output/engine-report.txt",
                    "digest": "output/engine-report.sha256",
                },
                (("report", "digest"),),
            )

    result = execute_prompt("anything", tmp_path, planner=EvilPlanner())
    assert result["status"] == "blocked"
    assert not (tmp_path / "output").exists()

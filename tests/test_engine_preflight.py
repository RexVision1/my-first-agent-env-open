from agent_core.engine import Step, StepStatus, run_plan


def test_invalid_later_arguments_do_not_execute_earlier_tool(tmp_path):
    calls = []

    def write_report(root, arguments):
        calls.append("report")

    def write_digest(root, arguments):
        calls.append("digest")

    steps = (
        Step(
            "report",
            "write_report",
            arguments={"content": "Valid content"},
        ),
        Step(
            "digest",
            "write_digest",
            depends_on=("report",),
            arguments={"unexpected": "value"},
        ),
    )

    status, results = run_plan(
        steps,
        tmp_path,
        {
            "write_report": write_report,
            "write_digest": write_digest,
        },
    )

    assert status == StepStatus.BLOCKED
    assert calls == []
    assert len(results) == 1
    assert results[0].reason == "Invalid digest arguments"


def test_invalid_report_arguments_do_not_execute(tmp_path):
    calls = []

    def write_report(root, arguments):
        calls.append("report")

    steps = (
        Step(
            "report",
            "write_report",
            arguments={"path": "../../outside.txt"},
        ),
    )

    status, _ = run_plan(
        steps,
        tmp_path,
        {"write_report": write_report},
    )

    assert status == StepStatus.BLOCKED
    assert calls == []
    assert not (tmp_path.parent / "outside.txt").exists()

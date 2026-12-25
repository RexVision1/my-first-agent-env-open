import json
from pathlib import Path

import pytest

from agent_core.engine import Step, StepStatus, report, run_plan, validate_plan


def test_success(tmp_path: Path):
    calls = []

    def tool(root, arguments):
        calls.append(arguments["text"])

    steps = (
        Step("a", "safe", arguments={"text": "hello"}),
        Step("b", "safe", ("a",), {"text": "world"}),
    )
    status, results = run_plan(steps, tmp_path, {"safe": tool})
    assert status == StepStatus.COMPLETE
    assert calls == ["hello", "world"]
    assert len(results) == 2


def test_unlisted_tool_stops_next_step(tmp_path: Path):
    calls = []
    steps = (Step("a", "unknown"), Step("b", "safe", ("a",)))
    status, results = run_plan(steps, tmp_path, {"safe": lambda *_: calls.append(1)})
    assert status == StepStatus.BLOCKED
    assert len(results) == 1
    assert calls == []


def test_tool_exception_stops(tmp_path: Path):
    def fail(*_):
        raise RuntimeError("internal test message")

    status, results = run_plan((Step("a", "fail"),), tmp_path, {"fail": fail})
    assert status == StepStatus.BLOCKED
    assert results[0].reason == "Tool failed: RuntimeError"


@pytest.mark.parametrize(
    "steps",
    [
        (Step("a", "x"), Step("a", "x")),
        (Step("b", "x", ("a",)), Step("a", "x")),
        (Step("a", "x", ("a",)),),
        (Step("", "x"),),
        (Step("a", ""),),
        (Step("a", "x", arguments={"a": 3}),),
    ],
)
def test_invalid_plan(steps):
    with pytest.raises(ValueError):
        validate_plan(steps)


def test_empty_plan_blocked(tmp_path: Path):
    assert run_plan((), tmp_path, {})[0] == StepStatus.BLOCKED


def test_report_json(tmp_path: Path):
    status, results = run_plan((Step("a", "unknown"),), tmp_path, {})
    data = json.loads(report(status, results))
    assert data["status"] == "blocked"
    assert data["steps"][0]["status"] == "blocked"

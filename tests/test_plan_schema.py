"""Security tests for untrusted LLM plans."""

import json

import pytest

from agent_core.plan_schema import parse_model_plan


def valid_plan():
    return {
        "steps": [
            {
                "id": "report",
                "tool": "write_report",
                "arguments": {"content": "Safe report"},
                "depends_on": [],
            },
            {
                "id": "digest",
                "tool": "write_digest",
                "arguments": {},
                "depends_on": ["report"],
            },
        ]
    }


def test_valid_plan():
    task = parse_model_plan(json.dumps(valid_plan()))
    assert len(task.steps) == 2
    assert task.steps[0].tool == "write_report"


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "[]",
        "{}",
        '{"steps":[]}',
        '{"steps":null}',
        "x" * 20000,
    ],
)
def test_invalid_responses(raw):
    with pytest.raises(ValueError):
        parse_model_plan(raw)


def test_unknown_tool():
    data = valid_plan()
    data["steps"][0]["tool"] = "run_shell"
    with pytest.raises(ValueError):
        parse_model_plan(json.dumps(data))


def test_path_traversal():
    data = valid_plan()
    data["steps"][0]["arguments"]["path"] = "../../Windows/System32"
    with pytest.raises(ValueError):
        parse_model_plan(json.dumps(data))


def test_extra_top_level_field():
    data = valid_plan()
    data["root"] = "C:/Windows"
    with pytest.raises(ValueError):
        parse_model_plan(json.dumps(data))


def test_wrong_dependency():
    data = valid_plan()
    data["steps"][1]["depends_on"] = []
    with pytest.raises(ValueError):
        parse_model_plan(json.dumps(data))


def test_extra_step():
    data = valid_plan()
    data["steps"].append(data["steps"][0])
    with pytest.raises(ValueError):
        parse_model_plan(json.dumps(data))


def test_invalid_content():
    data = valid_plan()
    data["steps"][0]["arguments"]["content"] = ""
    with pytest.raises(ValueError):
        parse_model_plan(json.dumps(data))


def test_plan_validation_has_no_side_effects(tmp_path):
    data = valid_plan()
    data["steps"][0]["tool"] = "delete_files"

    with pytest.raises(ValueError):
        parse_model_plan(json.dumps(data))

    assert list(tmp_path.iterdir()) == []

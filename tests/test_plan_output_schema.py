import json

from agent_core.plan_output_schema import get_plan_output_schema
from agent_core.plan_schema import parse_model_plan


def test_schema_root_is_strict():
    schema = get_plan_output_schema()

    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert schema["required"] == ["steps"]


def test_schema_has_two_tool_variants():
    schema = get_plan_output_schema()
    variants = schema["properties"]["steps"]["items"]["anyOf"]

    assert len(variants) == 2
    assert {variant["properties"]["tool"]["enum"][0] for variant in variants} == {
        "write_report",
        "write_digest",
    }

    for variant in variants:
        assert variant["additionalProperties"] is False
        assert set(variant["required"]) == set(variant["properties"])
        assert variant["properties"]["arguments"]["additionalProperties"] is False


def test_schema_copy_is_independent():
    first = get_plan_output_schema()
    second = get_plan_output_schema()

    first["properties"]["steps"]["items"]["anyOf"].clear()

    assert len(second["properties"]["steps"]["items"]["anyOf"]) == 2


def test_existing_plan_parser_still_accepts_valid_plan():
    plan = {
        "steps": [
            {
                "id": "report",
                "tool": "write_report",
                "arguments": {"content": "Schema integration test"},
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

    task = parse_model_plan(json.dumps(plan))

    assert len(task.steps) == 2
    assert task.steps[0].tool == "write_report"
    assert task.steps[1].tool == "write_digest"

"""Strict, fail-closed schema for model-proposed plans."""

from __future__ import annotations

import json
from typing import Any

from agent_core.contracts import TaskContract
from agent_core.engine import Step
from agent_core.planner import PlannedTask

MAX_RESPONSE_BYTES = 16384
MAX_STEPS = 2


def parse_model_plan(raw: str) -> PlannedTask:
    """Validate untrusted model output without side effects."""
    if not isinstance(raw, str):
        raise ValueError("Model output must be text")

    if len(raw.encode("utf-8")) > MAX_RESPONSE_BYTES:
        raise ValueError("Model response too large")

    try:
        data: Any = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid JSON") from exc

    if not isinstance(data, dict):
        raise ValueError("Plan must be an object")

    if set(data) != {"steps"}:
        raise ValueError("Unexpected plan fields")

    steps = data["steps"]
    if not isinstance(steps, list) or len(steps) != MAX_STEPS:
        raise ValueError("Exactly two steps required")

    report, digest = steps
    if not isinstance(report, dict) or not isinstance(digest, dict):
        raise ValueError("Steps must be objects")

    if set(report) != {"id", "tool", "arguments", "depends_on"}:
        raise ValueError("Invalid report fields")

    if (
        report["id"] != "report"
        or report["tool"] != "write_report"
        or report["depends_on"] != []
    ):
        raise ValueError("Invalid report step")

    args = report["arguments"]
    if not isinstance(args, dict) or set(args) != {"content"}:
        raise ValueError("Invalid report arguments")

    content = args["content"]
    if (
        not isinstance(content, str)
        or not 1 <= len(content) <= 2000
        or "\x00" in content
    ):
        raise ValueError("Invalid report content")

    if set(digest) != {"id", "tool", "arguments", "depends_on"}:
        raise ValueError("Invalid digest fields")

    if (
        digest["id"] != "digest"
        or digest["tool"] != "write_digest"
        or digest["arguments"] != {}
        or digest["depends_on"] != ["report"]
    ):
        raise ValueError("Invalid digest step")

    return PlannedTask(
        steps=(
            Step("report", "write_report", arguments={"content": content}),
            Step("digest", "write_digest", depends_on=("report",)),
        ),
        contract=TaskContract(
            "planner-demo",
            "Create and verify report",
            ("report", "digest"),
        ),
        paths={
            "report": "output/engine-report.txt",
            "digest": "output/engine-report.sha256",
        },
        digest_pairs=(("report", "digest"),),
    )

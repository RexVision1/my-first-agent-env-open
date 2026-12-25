"""Portable, fail-closed execution engine for explicitly allowed tools."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class Step:
    step_id: str
    tool: str
    depends_on: tuple[str, ...] = ()
    arguments: dict[str, str] | None = None


@dataclass(frozen=True)
class StepResult:
    step_id: str
    tool: str
    status: StepStatus
    reason: str


Tool = Callable[[Path, dict[str, str]], None]


def validate_plan(steps: tuple[Step, ...]) -> None:
    """Reject invalid or out-of-order plans before running any tools."""
    seen: set[str] = set()
    for step in steps:
        if not step.step_id or step.step_id in seen or not step.tool:
            raise ValueError("Missing or duplicate step ID, or missing tool")
        if any(dep not in seen for dep in step.depends_on):
            raise ValueError("Dependencies must refer to earlier steps")
        if step.arguments is not None and (
            not isinstance(step.arguments, dict)
            or any(
                not isinstance(k, str) or not isinstance(v, str)
                for k, v in step.arguments.items()
            )
        ):
            raise ValueError("Tool arguments must be string mappings")
        seen.add(step.step_id)


def run_plan(
    steps: tuple[Step, ...], root: Path, tools: dict[str, Tool]
) -> tuple[StepStatus, tuple[StepResult, ...]]:
    """Run an ordered plan with a tool allowlist and stop on first failure."""
    try:
        validate_plan(steps)
    except ValueError as exc:
        return StepStatus.BLOCKED, (
            StepResult("plan", "validator", StepStatus.BLOCKED, str(exc)),
        )
    if not steps:
        return StepStatus.BLOCKED, (
            StepResult("plan", "validator", StepStatus.BLOCKED, "Empty plan"),
        )

    # Preflight every tool before any side effects.
    # Preflight every tool and its arguments before any side effects.
    for step in steps:
        if step.tool not in tools:
            return StepStatus.BLOCKED, (
                StepResult(
                    step.step_id,
                    step.tool,
                    StepStatus.BLOCKED,
                    "Tool not allowed",
                ),
            )

        arguments = step.arguments or {}

        if step.tool == "write_report":
            content = arguments.get("content")
            if (
                set(arguments) != {"content"}
                or not isinstance(content, str)
                or not 1 <= len(content) <= 2000
                or "\x00" in content
            ):
                return StepStatus.BLOCKED, (
                    StepResult(
                        step.step_id,
                        step.tool,
                        StepStatus.BLOCKED,
                        "Invalid report arguments",
                    ),
                )

        elif step.tool == "write_digest" and arguments:
            return StepStatus.BLOCKED, (
                StepResult(
                    step.step_id,
                    step.tool,
                    StepStatus.BLOCKED,
                    "Invalid digest arguments",
                ),
            )

    results: list[StepResult] = []
    completed: set[str] = set()
    for step in steps:
        if not all(dep in completed for dep in step.depends_on):
            results.append(
                StepResult(
                    step.step_id, step.tool, StepStatus.BLOCKED, "Dependency blocked"
                )
            )
            break
        tool = tools.get(step.tool)
        if tool is None:
            results.append(
                StepResult(
                    step.step_id, step.tool, StepStatus.BLOCKED, "Tool not allowed"
                )
            )
            break
        try:
            tool(root, step.arguments or {})
        except Exception as exc:
            results.append(
                StepResult(
                    step.step_id,
                    step.tool,
                    StepStatus.BLOCKED,
                    f"Tool failed: {type(exc).__name__}",
                )
            )
            break
        results.append(
            StepResult(step.step_id, step.tool, StepStatus.COMPLETE, "Tool returned")
        )
        completed.add(step.step_id)

    status = (
        StepStatus.COMPLETE
        if len(results) == len(steps)
        and all(item.status == StepStatus.COMPLETE for item in results)
        else StepStatus.BLOCKED
    )
    return status, tuple(results)


def report(status: StepStatus, results: tuple[StepResult, ...]) -> str:
    """Return machine-readable execution trace (not independent evidence)."""
    return json.dumps(
        {
            "status": status.value,
            "steps": [
                {**asdict(item), "status": item.status.value} for item in results
            ],
            "limitations": "Tool return is not independent output verification.",
        },
        ensure_ascii=False,
        indent=2,
    )

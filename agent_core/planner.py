"""Offline planner with strict parsing; no arbitrary code or shell execution."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from agent_core.contracts import TaskContract
from agent_core.engine import Step
from agent_core.engine_demo import write_digest, write_report
from agent_core.gated import run_gated


@dataclass(frozen=True)
class PlannedTask:
    steps: tuple[Step, ...]
    contract: TaskContract
    paths: dict[str, str]
    digest_pairs: tuple[tuple[str, str], ...]


class MockPlanner:
    """Recognize one safe task type, with explicit limits."""

    PREFIX = "建立驗證報告："

    def plan(self, prompt: str) -> PlannedTask:
        if not isinstance(prompt, str) or not prompt.startswith(self.PREFIX):
            raise ValueError("Unsupported task")
        content = prompt[len(self.PREFIX) :].strip()
        if not content or len(content) > 2000 or "\x00" in content:
            raise ValueError("Report content must contain 1-2000 valid characters")
        return PlannedTask(
            steps=(
                Step("report", "write_report", arguments={"content": content}),
                Step("digest", "write_digest", depends_on=("report",)),
            ),
            contract=TaskContract(
                "planner-demo", "Create and verify report", ("report", "digest")
            ),
            paths={
                "report": "output/engine-report.txt",
                "digest": "output/engine-report.sha256",
            },
            digest_pairs=(("report", "digest"),),
        )


def execute_prompt(prompt: str, root: Path, planner: MockPlanner | None = None) -> dict:
    """Plan, validate tool allowlist, execute, and gate evidence."""
    selected = planner if planner is not None else MockPlanner()
    try:
        task = selected.plan(prompt)
    except (ValueError, TypeError) as exc:
        return {"status": "blocked", "reason": str(exc), "steps": [], "evidence": []}
    if not isinstance(task, PlannedTask):
        return {
            "status": "blocked",
            "reason": "Invalid planner output",
            "steps": [],
            "evidence": [],
        }
    # Validate the entire executable plan before allowing any side effects.
    if (
        len(task.steps) != 2
        or task.steps[0].step_id != "report"
        or task.steps[0].tool != "write_report"
        or task.steps[0].depends_on != ()
        or not isinstance(task.steps[0].arguments, dict)
        or set(task.steps[0].arguments) != {"content"}
        or not isinstance(task.steps[0].arguments["content"], str)
        or not 1 <= len(task.steps[0].arguments["content"]) <= 2000
        or "\x00" in task.steps[0].arguments["content"]
        or task.steps[1] != Step("digest", "write_digest", depends_on=("report",))
        or task.contract.required_evidence != ("report", "digest")
        or task.paths
        != {
            "report": "output/engine-report.txt",
            "digest": "output/engine-report.sha256",
        }
        or task.digest_pairs != (("report", "digest"),)
    ):
        return {
            "status": "blocked",
            "reason": "Unapproved execution plan",
            "steps": [],
            "evidence": [],
        }
    # Create the requested sandbox only after plan validation.
    if root.is_symlink():
        raise ValueError("Sandbox root must not be a symlink")
    root.mkdir(parents=True, exist_ok=True)
    return run_gated(
        task.steps,
        root,
        {"write_report": write_report, "write_digest": write_digest},
        task.contract,
        task.paths,
        task.digest_pairs,
    )

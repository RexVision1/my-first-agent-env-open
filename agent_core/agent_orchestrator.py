"""Read-only P0 three-role orchestration; no patch application or execution.

The existing trusted-mock workflow remains the sole executable workflow until
the P1 patch guard, approval binding and sandbox isolation are implemented.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from pydantic import ValidationError

from agent_core.agent_roles import AgentRole, role_config
from agent_core.agent_schemas import PatchProposal, ReviewResult, TaskSpec
from agent_core.model_providers import ProviderError, mlx_chat


class AgentOutputError(ValueError):
    pass


@dataclass(frozen=True)
class ProposalBundle:
    spec: TaskSpec
    patch: PatchProposal
    review: ReviewResult
    status: str


def _parse_json(text: str, schema: type):
    try:
        return schema.model_validate_json(text.strip())
    except (ValidationError, ValueError) as exc:
        raise AgentOutputError("Model output did not match the required JSON schema") from exc


def ask_role(role: AgentRole, prompt: str) -> str:
    config = role_config(role)
    return mlx_chat(
        prompt,
        model=config.model,
        base_url=config.base_url,
        system_prompt=config.system_prompt,
    ).text


def propose_and_review(goal: str, *, task_id: str, allowed_files: list[str]) -> ProposalBundle:
    """No filesystem writes, shell execution, or implied human approval."""
    if not goal.strip() or len(goal) > 1000 or not task_id:
        raise ValueError("Invalid goal or task ID")
    if not allowed_files:
        raise ValueError("Server-owned allowed_files required")
    # Server-owned scope; CHIEF is not allowed to expand it.
    spec = _parse_json(
        ask_role(
            AgentRole.CHIEF,
            "Return ONLY JSON matching keys task_id, summary, requirements, "
            "allowed_files, acceptance_criteria. No markdown.\n"
            + json.dumps({"task_id": task_id, "goal": goal, "allowed_files": allowed_files}),
        ),
        TaskSpec,
    )
    if spec.task_id != task_id or not set(spec.allowed_files).issubset(set(allowed_files)):
        raise AgentOutputError("CHIEF changed task ID or exceeded server-owned scope")
    patch = _parse_json(
        ask_role(
            AgentRole.CODER,
            "Return ONLY JSON matching keys task_id, unified_diff, changed_files, "
            "explanation. Do not execute.\n"
            + spec.model_dump_json(),
        ),
        PatchProposal,
    )
    if patch.task_id != task_id or not set(patch.changed_files).issubset(
        set(spec.allowed_files)
    ):
        raise AgentOutputError("CODER changed task ID or exceeded approved scope")
    review = _parse_json(
        ask_role(
            AgentRole.REVIEWER,
            "Return ONLY JSON matching keys task_id, verdict, findings, summary. "
            "Review independently against original requirements; do not trust "
            "the coder's explanation.\n"
            + json.dumps(
                {
                    "goal": goal,
                    "spec": spec.model_dump(),
                    "diff": patch.unified_diff,
                }
            ),
        ),
        ReviewResult,
    )
    if review.task_id != task_id:
        raise AgentOutputError("REVIEWER changed task ID")
    return ProposalBundle(spec, patch, review, "AWAITING_HUMAN_APPROVAL")

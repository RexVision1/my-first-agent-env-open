"""Small, deterministic task contracts and evidence checks."""

from dataclasses import dataclass
from enum import StrEnum


class Status(StrEnum):
    COMPLETE = "complete"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class TaskContract:
    task_id: str
    goal: str
    required_evidence: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.task_id.strip() or not self.goal.strip():
            raise ValueError("Task ID and goal are required")
        if not self.required_evidence:
            raise ValueError("At least one evidence requirement is required")
        if any(not item.strip() for item in self.required_evidence):
            raise ValueError("Evidence requirement cannot be blank")
        if len(set(self.required_evidence)) != len(self.required_evidence):
            raise ValueError("Evidence requirements must be unique")


@dataclass(frozen=True)
class Evidence:
    requirement: str
    source: str
    verified: bool


def evaluate(contract: TaskContract, evidence: tuple[Evidence, ...]) -> Status:
    """Only independently marked verified evidence satisfies a requirement.

    This function does not independently verify source authenticity; callers
    must perform verification before setting verified=True.
    """
    verified = {
        item.requirement for item in evidence if item.verified and item.source.strip()
    }
    if all(requirement in verified for requirement in contract.required_evidence):
        return Status.COMPLETE
    return Status.BLOCKED

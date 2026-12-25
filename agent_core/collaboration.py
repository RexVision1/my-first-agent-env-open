"""Offline Architect / Arena collaboration with deterministic Mock agents."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Protocol


@dataclass(frozen=True)
class Proposal:
    author: str
    goal: str
    title: str
    approach: str
    report_content: str


@dataclass(frozen=True)
class Review:
    reviewer: str
    target: str
    score: int
    strengths: str
    risks: str


@dataclass(frozen=True)
class ArenaDecision:
    winner: Proposal
    proposals: tuple[Proposal, ...]
    reviews: tuple[Review, ...]


class ArchitectAgent(Protocol):
    name: str

    def propose(self, goal: str) -> Proposal: ...

    def review(self, proposal: Proposal) -> Review: ...


class MockArchitect:
    """Deterministic, offline proposal and peer-review agent."""

    def __init__(self, name: str, style: str) -> None:
        if style not in {"concise", "verification"}:
            raise ValueError("Unknown architect style")
        self.name = name
        self.style = style

    def propose(self, goal: str) -> Proposal:
        if not isinstance(goal, str):
            raise ValueError("Goal must be text")

        goal = goal.strip()
        if not goal or len(goal) > 1000 or "\x00" in goal:
            raise ValueError("Goal must contain 1-1000 valid characters")

        if self.style == "concise":
            return Proposal(
                author=self.name,
                goal=goal,
                title="Minimal implementation",
                approach="Prefer a small implementation with fewer components.",
                report_content=f"Goal: {goal}\nApproach: minimal implementation.",
            )

        return Proposal(
            author=self.name,
            goal=goal,
            title="Verification-first implementation",
            approach=(
                "Prefer explicit checks, bounded execution, "
                "and independently verified evidence."
            ),
            report_content=(
                f"Goal: {goal}\n"
                "Approach: verification-first implementation.\n"
                "Checks: preflight, sandbox, evidence, SHA-256."
            ),
        )

    def review(self, proposal: Proposal) -> Review:
        if proposal.author == self.name:
            raise ValueError("Self-review is not allowed")

        # Explicit Mock rubric, not a real LLM assessment.
        verification = (
            proposal.title == "Verification-first implementation"
            and proposal.approach
            == (
                "Prefer explicit checks, bounded execution, "
                "and independently verified evidence."
            )
        )
        return Review(
            reviewer=self.name,
            target=proposal.author,
            score=90 if verification else 75,
            strengths=(
                "Explicit verification and evidence."
                if verification
                else "Small implementation surface."
            ),
            risks=(
                "Additional validation work."
                if verification
                else "Less explicit verification detail."
            ),
        )


def run_arena(
    goal: str,
    agents: tuple[ArchitectAgent, ArchitectAgent],
) -> ArenaDecision:
    """Generate two proposals, cross-review, and choose deterministically."""
    if len(agents) != 2 or agents[0].name == agents[1].name:
        raise ValueError("Arena requires two distinct architects")

    first, second = agents
    proposals = (first.propose(goal), second.propose(goal))

    if (
        proposals[0].author != first.name
        or proposals[1].author != second.name
        or any(p.goal != goal.strip() for p in proposals)
    ):
        raise ValueError("Invalid architect proposal")

    reviews = (
        second.review(proposals[0]),
        first.review(proposals[1]),
    )

    for review, proposal, reviewer in zip(
        reviews, proposals, (second, first), strict=True
    ):
        if (
            review.target != proposal.author
            or review.reviewer != reviewer.name
            or type(review.score) is not int
            or not 0 <= review.score <= 100
        ):
            raise ValueError("Invalid peer review")

    # Stable tie-breaker: first proposal wins equal scores.
    winner_index = 0 if reviews[0].score >= reviews[1].score else 1

    return ArenaDecision(
        winner=proposals[winner_index],
        proposals=proposals,
        reviews=reviews,
    )


def decision_as_dict(decision: ArenaDecision) -> dict:
    return {
        "proposals": [asdict(p) for p in decision.proposals],
        "reviews": [asdict(r) for r in decision.reviews],
        "winner": asdict(decision.winner),
    }

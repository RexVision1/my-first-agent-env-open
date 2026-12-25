"""Deterministic offline Coding and Reviewer agents."""

from __future__ import annotations

import ast
from typing import Protocol

from agent_core.collaboration import Proposal


class CodingAgent(Protocol):
    def generate(self, attempt: int) -> str: ...


class ReviewerAgent(Protocol):
    def review(self, source: str) -> tuple[bool, str]: ...


class MockCodingAgent:
    def generate(self, attempt: int) -> str:
        if attempt == 1:
            return "def add(a: int, b: int) -> int:\n    return a - b\n"
        if attempt >= 2:
            return "def add(a: int, b: int) -> int:\n    return a + b\n"
        raise ValueError("Attempt must be positive")


class MockReviewerAgent:
    def review(self, source: str) -> tuple[bool, str]:
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            return False, f"Invalid Python syntax: {exc.msg}"

        if len(tree.body) != 1:
            return False, "Expected exactly one function"

        function = tree.body[0]
        if not isinstance(function, ast.FunctionDef):
            return False, "Expected a function definition"

        if function.name != "add" or len(function.body) != 1:
            return False, "Unexpected function structure"

        statement = function.body[0]
        if not isinstance(statement, ast.Return):
            return False, "Expected a return statement"

        expression = statement.value
        if not isinstance(expression, ast.BinOp):
            return False, "Expected a binary operation"

        if not isinstance(expression.op, ast.Add):
            return False, "Semantic error: add() must use addition"

        return True, "PASS: add() uses addition"


class ProposalCodingAgent:
    """Mock coder whose allowed task is selected from a real Proposal."""

    def __init__(self, proposal: Proposal):
        if not isinstance(proposal, Proposal):
            raise TypeError("A Proposal is required")
        if not proposal.goal.strip() or "\x00" in proposal.goal:
            raise ValueError("Invalid proposal goal")

        # The unified Mock supports one deliberately narrow coding task.
        # The proposal selects the verification-first implementation contract.
        if proposal.title != "Verification-first implementation":
            raise ValueError("Unsupported Mock proposal strategy")
        if "verification-first" not in proposal.report_content:
            raise ValueError("Proposal content does not match its strategy")

        self.proposal = proposal
        self.calls = 0
        self._mock = MockCodingAgent()

    def generate(self, attempt: int) -> str:
        self.calls += 1
        return self._mock.generate(attempt)

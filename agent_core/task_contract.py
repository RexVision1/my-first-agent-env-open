"""Finite, validated Goal-to-Task contracts for the trusted offline MVP."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class TaskContract:
    schema_version: int
    task_id: str
    goal: str
    module: str
    function: str
    operator: str
    cases: tuple[tuple[int, int, int], ...]
    parameters: tuple[str, str] = ("a", "b")
    return_annotation: str = "int"

    def payload(self) -> dict:
        return asdict(self)

    def digest(self) -> str:
        data = json.dumps(
            self.payload(), sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        return hashlib.sha256(data.encode("utf-8")).hexdigest()


def contract_from_goal(goal: str) -> TaskContract:
    if (
        not isinstance(goal, str)
        or not goal.strip()
        or len(goal) > 1000
        or "\x00" in goal
    ):
        raise ValueError("Invalid goal")
    normalized = goal.casefold()
    add = any(
        term in normalized
        for term in ("相加", "加法", "加總", "addition", "add", "sum")
    )
    multiply = any(
        term in normalized
        for term in ("相乘", "乘法", "乘積", "multiply", "multiplication", "product")
    )
    if add == multiply:
        raise ValueError("Goal must unambiguously specify addition OR multiplication")
    if add:
        return TaskContract(
            1,
            "binary-add-v1",
            goal,
            "calculator_add.py",
            "add",
            "+",
            ((2, 3, 5), (-2, 2, 0), (0, 0, 0)),
        )
    return TaskContract(
        1,
        "binary-multiply-v1",
        goal,
        "calculator_multiply.py",
        "multiply",
        "*",
        ((2, 3, 6), (-2, 2, -4), (0, 9, 0)),
    )

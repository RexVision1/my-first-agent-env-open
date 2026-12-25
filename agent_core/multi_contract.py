"""Finite, immutable multi-file contracts for the trusted offline agent."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class MultiFileContract:
    schema_version: int
    task_id: str
    goal: str
    operation: str
    core_module: str
    service_module: str
    test_module: str
    core_function: str
    service_function: str
    cases: tuple[tuple[int, int, int], ...]

    def payload(self) -> dict:
        return asdict(self)

    def digest(self) -> str:
        encoded = json.dumps(
            self.payload(),
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @property
    def artifacts(self) -> tuple[str, str, str]:
        return (self.core_module, self.service_module, self.test_module)


def multi_contract_from_goal(goal: str) -> MultiFileContract:
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 1000:
        raise ValueError("Invalid goal")
    if "\x00" in goal:
        raise ValueError("Invalid goal")
    normalized = goal.casefold()
    add = any(word in normalized for word in ("相加", "加法", "addition", "add"))
    multiply = any(
        word in normalized for word in ("相乘", "乘法", "multiply", "multiplication")
    )
    if add == multiply:
        raise ValueError("Goal must specify exactly one supported operation")
    if add:
        return MultiFileContract(
            2,
            "multi-add-v1",
            goal,
            "+",
            "core_add.py",
            "service_add.py",
            "test_multi_add.py",
            "add",
            "calculate_add",
            ((2, 3, 5), (-2, 2, 0), (0, 0, 0)),
        )
    return MultiFileContract(
        2,
        "multi-multiply-v1",
        goal,
        "*",
        "core_multiply.py",
        "service_multiply.py",
        "test_multi_multiply.py",
        "multiply",
        "calculate_multiply",
        ((2, 3, 6), (-2, 2, -4), (0, 9, 0)),
    )

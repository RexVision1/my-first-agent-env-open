"""Explicit, fail-closed human approval gate."""

from __future__ import annotations

from enum import StrEnum


class Approval(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


def request_approval(
    *,
    approve: bool = False,
    reject: bool = False,
    interactive: bool = True,
) -> Approval:
    if approve and reject:
        raise ValueError("Cannot approve and reject simultaneously")

    if reject:
        return Approval.REJECTED

    if approve:
        return Approval.APPROVED

    if not interactive:
        return Approval.REJECTED

    try:
        answer = input("\nApprove selected plan? Type YES to execute: ")
    except EOFError, KeyboardInterrupt:
        return Approval.REJECTED

    # No default approval; only an exact YES authorizes execution.
    return Approval.APPROVED if answer == "YES" else Approval.REJECTED

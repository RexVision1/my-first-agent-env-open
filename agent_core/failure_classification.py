"""Stable, deterministic diagnostic labels for the existing trusted mock workflow.

Classification is descriptive only: it never overrides Reviewer, Ruff, pytest,
or the independent evidence verifier's decisions.
"""

from __future__ import annotations

SUCCESS = "NONE"
CONTRACT_MISMATCH = "CONTRACT_MISMATCH"
CROSS_FILE_INTERFACE_ERROR = "CROSS_FILE_INTERFACE_ERROR"
LINT_ERROR = "LINT_ERROR"
TEST_FAILURE = "TEST_FAILURE"
EVIDENCE_TAMPERED = "EVIDENCE_TAMPERED"
EVIDENCE_MISSING = "EVIDENCE_MISSING"
EVIDENCE_INVALID = "EVIDENCE_INVALID"


def classify_attempt(
    *,
    review_pass: bool,
    review_message: str,
    ruff_pass: bool,
    pytest_pass: bool,
) -> tuple[str, ...]:
    """Return every applicable failure, rather than hiding concurrent failures."""
    labels: list[str] = []
    if not review_pass:
        message = review_message.casefold()
        if (
            "cross-file" in message
            or "service call" in message
            or "service signature" in message
        ):
            labels.append(CROSS_FILE_INTERFACE_ERROR)
        else:
            labels.append(CONTRACT_MISMATCH)
    if not ruff_pass:
        labels.append(LINT_ERROR)
    if not pytest_pass:
        labels.append(TEST_FAILURE)
    return tuple(labels) or (SUCCESS,)


def classify_evidence(findings: tuple[str, ...]) -> str:
    """Classify verifier findings; never infer integrity from a previous run."""
    if findings == ("All hashes match",):
        return SUCCESS
    lowered = " ".join(findings).casefold()
    if "tampered" in lowered or "sha-256 mismatch" in lowered:
        return EVIDENCE_TAMPERED
    if "missing" in lowered or "unsafe artifact" in lowered:
        return EVIDENCE_MISSING
    return EVIDENCE_INVALID

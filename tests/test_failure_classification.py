"""Regression tests for final milestone diagnostic labels."""

import pytest

from agent_core.failure_classification import classify_attempt, classify_evidence


def test_success():
    assert classify_attempt(
        review_pass=True,
        review_message="PASS",
        ruff_pass=True,
        pytest_pass=True,
    ) == ("NONE",)
    assert classify_evidence(("All hashes match",)) == "NONE"


def test_interface_and_test_failure():
    assert classify_attempt(
        review_pass=False,
        review_message="Cross-file import does not match core interface",
        ruff_pass=True,
        pytest_pass=False,
    ) == ("CROSS_FILE_INTERFACE_ERROR", "TEST_FAILURE")


def test_multiple_independent_failures():
    assert classify_attempt(
        review_pass=False,
        review_message="Core operation differs from contract",
        ruff_pass=False,
        pytest_pass=False,
    ) == ("CONTRACT_MISMATCH", "LINT_ERROR", "TEST_FAILURE")


@pytest.mark.parametrize(
    "finding,expected",
    [
        ("Tampered artifact: service_add.py", "EVIDENCE_TAMPERED"),
        ("Manifest SHA-256 mismatch", "EVIDENCE_TAMPERED"),
        ("Missing or unsafe artifact: core_add.py", "EVIDENCE_MISSING"),
        ("Manifest or checksum file missing/unsafe", "EVIDENCE_MISSING"),
        ("Manifest status is not COMPLETE", "EVIDENCE_INVALID"),
    ],
)
def test_evidence_labels(finding, expected):
    assert classify_evidence((finding,)) == expected

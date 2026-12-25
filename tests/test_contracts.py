import pytest

from agent_core.contracts import Evidence, Status, TaskContract, evaluate


def test_complete_only_with_all_verified_evidence():
    task = TaskContract("t-1", "Check output", ("file", "test"))
    items = (
        Evidence("file", "output/report.txt", True),
        Evidence("test", "pytest output", True),
    )
    assert evaluate(task, items) == Status.COMPLETE


@pytest.mark.parametrize(
    "items",
    [
        (),
        (Evidence("file", "output/report.txt", True),),
        (
            Evidence("file", "output/report.txt", False),
            Evidence("test", "pytest", True),
        ),
        (Evidence("file", "", True), Evidence("test", "pytest", True)),
    ],
)
def test_missing_or_unverified_evidence_blocks(items):
    task = TaskContract("t-1", "Check output", ("file", "test"))
    assert evaluate(task, items) == Status.BLOCKED


def test_invalid_contract_rejected():
    with pytest.raises(ValueError):
        TaskContract("", "Check output", ("file",))
    with pytest.raises(ValueError):
        TaskContract("t-1", "Check output", ())
    with pytest.raises(ValueError):
        TaskContract("t-1", "Check output", ("file", "file"))

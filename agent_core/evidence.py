"""Local file evidence validation for deterministic task completion."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from agent_core.contracts import Status, TaskContract


@dataclass(frozen=True)
class FileEvidenceResult:
    requirement: str
    path: str
    verified: bool
    reason: str
    sha256_hex: str | None = None


def validate_file(
    root: Path, requirement: str, relative_path: str
) -> FileEvidenceResult:
    """Check a regular, nonblank file under root without following escaping paths."""
    if not requirement.strip() or not relative_path.strip():
        return FileEvidenceResult(
            requirement, relative_path, False, "Blank requirement or path"
        )

    base = root.resolve()
    candidate = Path(relative_path)
    if candidate.is_absolute() or ".." in candidate.parts:
        return FileEvidenceResult(requirement, relative_path, False, "Unsafe path")

    resolved = (base / candidate).resolve()
    if not resolved.is_relative_to(base) or resolved == base:
        return FileEvidenceResult(
            requirement, relative_path, False, "Path escapes project root"
        )
    if not resolved.is_file():
        return FileEvidenceResult(
            requirement, relative_path, False, "File not found or not regular"
        )

    try:
        data = resolved.read_bytes()
    except OSError:
        return FileEvidenceResult(requirement, relative_path, False, "File unreadable")

    if not data.strip():
        return FileEvidenceResult(
            requirement, relative_path, False, "File is empty or whitespace"
        )
    return FileEvidenceResult(
        requirement,
        relative_path,
        True,
        "File exists and is nonblank",
        sha256(data).hexdigest(),
    )


def evaluate_files(
    contract: TaskContract, root: Path, file_requirements: dict[str, str]
) -> tuple[Status, tuple[FileEvidenceResult, ...]]:
    """Fail closed if any required file evidence is missing or invalid."""
    results = tuple(
        validate_file(root, requirement, file_requirements.get(requirement, ""))
        for requirement in contract.required_evidence
    )
    status = (
        Status.COMPLETE
        if all(result.verified for result in results)
        else Status.BLOCKED
    )
    return status, results

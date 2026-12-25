"""Strict model-output contracts. Model text is untrusted until validated."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TaskSpec(StrictModel):
    task_id: str = Field(min_length=1, max_length=128)
    summary: str = Field(min_length=1, max_length=2000)
    requirements: list[str] = Field(min_length=1, max_length=30)
    allowed_files: list[str] = Field(min_length=1, max_length=40)
    acceptance_criteria: list[str] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def validate_paths(self) -> "TaskSpec":
        from pathlib import PurePosixPath

        for name in self.allowed_files:
            path = PurePosixPath(name)
            if (
                not name
                or "\\" in name
                or "\x00" in name
                or path.is_absolute()
                or ".." in path.parts
                or path.as_posix() != name
                or name.startswith(".")
            ):
                raise ValueError("Unsafe allowed file path")
        if len(set(self.allowed_files)) != len(self.allowed_files):
            raise ValueError("Duplicate allowed file")
        return self


class PatchProposal(StrictModel):
    task_id: str = Field(min_length=1, max_length=128)
    unified_diff: str = Field(min_length=1, max_length=120000)
    changed_files: list[str] = Field(min_length=1, max_length=40)
    explanation: str = Field(max_length=4000)


class ReviewFinding(StrictModel):
    severity: Literal["critical", "high", "medium", "low"]
    file: str = Field(max_length=512)
    description: str = Field(min_length=1, max_length=2000)


class ReviewResult(StrictModel):
    task_id: str = Field(min_length=1, max_length=128)
    verdict: Literal["pass", "fail"]
    findings: list[ReviewFinding] = Field(max_length=100)
    summary: str = Field(max_length=4000)

    @model_validator(mode="after")
    def fail_on_findings(self) -> "ReviewResult":
        if self.verdict == "pass" and any(
            item.severity in {"critical", "high"} for item in self.findings
        ):
            raise ValueError("High-severity findings cannot pass")
        return self

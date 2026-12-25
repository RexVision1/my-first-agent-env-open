"""Planner and execution gate regression tests."""

from dataclasses import replace
from pathlib import Path

import pytest

from agent_core.engine import Step
from agent_core.planner import MockPlanner, execute_prompt


def test_success(tmp_path: Path):
    result = execute_prompt("建立驗證報告：hello", tmp_path)
    assert result["status"] == "complete"
    assert all(item["verified"] for item in result["evidence"])
    assert result["checks"][0]["verified"]


def test_existing_files_block(tmp_path: Path):
    assert execute_prompt("建立驗證報告：hello", tmp_path)["status"] == "complete"
    assert execute_prompt("建立驗證報告：again", tmp_path)["status"] == "blocked"


@pytest.mark.parametrize(
    "prompt", ["刪除所有檔案", "建立驗證報告：", "建立驗證報告：" + "x" * 2001]
)
def test_invalid_prompts_block(prompt: str, tmp_path: Path):
    assert execute_prompt(prompt, tmp_path)["status"] == "blocked"
    assert not (tmp_path / "output").exists()


def test_plan_dependency():
    task = MockPlanner().plan("建立驗證報告：hello")
    assert task.steps[1].depends_on == ("report",)


def test_injected_tool_rejected(tmp_path: Path):
    class BadPlanner(MockPlanner):
        def plan(self, prompt: str):
            task = super().plan(prompt)
            return replace(task, steps=(Step("bad", "delete_all"),))

    assert (
        execute_prompt("建立驗證報告：hello", tmp_path, BadPlanner())["status"]
        == "blocked"
    )
    assert not (tmp_path / "output").exists()


def test_injected_path_rejected(tmp_path: Path):
    class BadPlanner(MockPlanner):
        def plan(self, prompt: str):
            task = super().plan(prompt)
            return replace(task, paths={"report": "../outside.txt", "digest": "x"})

    assert (
        execute_prompt("建立驗證報告：hello", tmp_path, BadPlanner())["status"]
        == "blocked"
    )
    assert not (tmp_path / "output").exists()

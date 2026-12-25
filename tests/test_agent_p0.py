import json

import pytest

from agent_core.agent_orchestrator import AgentOutputError, propose_and_review
from agent_core.agent_roles import AgentRole, role_config
from agent_core.agent_schemas import ReviewResult, TaskSpec


def test_shared_model_distinct_roles(monkeypatch):
    monkeypatch.delenv("CHIEF_MODEL", raising=False)
    monkeypatch.delenv("REVIEWER_MODEL", raising=False)
    assert role_config(AgentRole.CHIEF).model == role_config(AgentRole.REVIEWER).model
    assert role_config(AgentRole.CHIEF).system_prompt != role_config(AgentRole.REVIEWER).system_prompt


def test_unsafe_scope_rejected():
    with pytest.raises(ValueError):
        TaskSpec(task_id="a", summary="a", requirements=["a"], allowed_files=["../escape.py"], acceptance_criteria=["a"])


def test_high_severity_cannot_pass():
    with pytest.raises(ValueError):
        ReviewResult(task_id="a", verdict="pass", findings=[{"severity": "high", "file": "a.py", "description": "bad"}], summary="ok")


def test_read_only_pipeline(monkeypatch):
    responses = {
        AgentRole.CHIEF: json.dumps({"task_id": "t1", "summary": "fix", "requirements": ["fix"], "allowed_files": ["a.py"], "acceptance_criteria": ["test"]}),
        AgentRole.CODER: json.dumps({"task_id": "t1", "unified_diff": "--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-old\n+new\n", "changed_files": ["a.py"], "explanation": "fix"}),
        AgentRole.REVIEWER: json.dumps({"task_id": "t1", "verdict": "pass", "findings": [], "summary": "ok"}),
    }
    monkeypatch.setattr("agent_core.agent_orchestrator.ask_role", lambda role, prompt: responses[role])
    bundle = propose_and_review("fix a", task_id="t1", allowed_files=["a.py"])
    assert bundle.status == "AWAITING_HUMAN_APPROVAL"


def test_chief_cannot_expand_scope(monkeypatch):
    monkeypatch.setattr("agent_core.agent_orchestrator.ask_role", lambda role, prompt: json.dumps({"task_id": "t1", "summary": "fix", "requirements": ["fix"], "allowed_files": ["other.py"], "acceptance_criteria": ["test"]}))
    with pytest.raises(AgentOutputError):
        propose_and_review("fix a", task_id="t1", allowed_files=["a.py"])

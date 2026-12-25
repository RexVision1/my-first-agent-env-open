"""Local, approval-gated OpenAI-compatible facade for trusted mock workflows."""

from __future__ import annotations

import hmac
import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from agent_core.agent_orchestrator import AgentOutputError, propose_and_review
from agent_core.model_providers import ProviderError
from agent_core.multi_contract import multi_contract_from_goal
from agent_core.multi_workflow import run_multi_workflow


class GoalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal: str = Field(min_length=1, max_length=1000)


class AgentProposalRequest(BaseModel):
    """Read-only P0 preview. No approval, patch application or execution."""

    model_config = ConfigDict(extra="forbid")
    goal: str = Field(min_length=1, max_length=1000)
    allowed_files: list[str] = Field(min_length=1, max_length=40)


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=1000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: Literal["trusted-mock-agent"]
    messages: list[ChatMessage] = Field(min_length=1, max_length=10)
    stream: bool = False
    tools: list[dict] | None = None
    tool_choice: str | dict | None = None


def create_app(
    *, api_key: str | None = None, artifacts_dir: Path | None = None
) -> FastAPI:
    secret = api_key if api_key is not None else os.getenv("AGENT_API_KEY", "")
    if len(secret) < 24:
        raise ValueError("AGENT_API_KEY must contain at least 24 characters")
    # Fixed server-owned path; clients cannot choose output paths.
    base = (artifacts_dir or Path("api-artifacts")).resolve()
    app = FastAPI(title="Trusted Mock Agent API", version="0.1.0")
    jobs: dict[str, dict] = {}
    lock = threading.Lock()

    def authenticate(authorization: str | None = Header(default=None)) -> None:
        expected = f"Bearer {secret}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Unauthorized")

    def propose(goal: str) -> dict:
        try:
            contract = multi_contract_from_goal(goal)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        with lock:
            if len(jobs) >= 100:
                raise HTTPException(status_code=429, detail="Job capacity reached")
            job_id = uuid.uuid4().hex
            job = {
                "id": job_id,
                "goal": goal,
                "task_id": contract.task_id,
                "status": "PENDING_APPROVAL",
                "coding_calls": 0,
                "evidence_pass": False,
                "attempts": [],
            }
            jobs[job_id] = job
            return dict(job)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/v1/models", dependencies=[Depends(authenticate)])
    def models() -> dict:
        return {
            "object": "list",
            "data": [
                {"id": "trusted-mock-agent", "object": "model", "owned_by": "local"}
            ],
        }

    @app.post(
        "/v1/chat/completions",
        dependencies=[Depends(authenticate)],
        response_model=None,
    )
    def chat(request: ChatRequest) -> dict | StreamingResponse:
        users = [
            message.content for message in request.messages if message.role == "user"
        ]
        if not users:
            raise HTTPException(status_code=422, detail="User goal required")
        job = propose(users[-1])
        content = (
            f"Goal accepted for review. Job: {job['id']}; contract: {job['task_id']}. "
            "Status: PENDING_APPROVAL. No code executed. "
            "Approve or reject using the separate authenticated "
            "/jobs/{id}/decision API."
        )
        completion_id = "chatcmpl-" + job["id"]
        created = int(time.time())
        if request.stream:

            def events():
                chunks = [
                    {"role": "assistant", "content": ""},
                    {"content": content},
                    {},
                ]
                for index, delta in enumerate(chunks):
                    chunk = {
                        "id": completion_id,
                        "object": "chat.completion.chunk",
                        "created": created,
                        "model": request.model,
                        "choices": [
                            {
                                "index": 0,
                                "delta": delta,
                                "finish_reason": "stop" if index == 2 else None,
                            }
                        ],
                    }
                    yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                yield "data: [DONE]\n\n"

            return StreamingResponse(
                events(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )
        return {
            "id": completion_id,
            "object": "chat.completion",
            "created": created,
            "model": request.model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }

    @app.post("/jobs", dependencies=[Depends(authenticate)])
    def create_job(request: GoalRequest) -> dict:
        return propose(request.goal)

    @app.get("/jobs/{job_id}", dependencies=[Depends(authenticate)])
    def get_job(job_id: str) -> dict:
        with lock:
            if job_id not in jobs:
                raise HTTPException(status_code=404, detail="Unknown job")
            return dict(jobs[job_id])

    @app.post("/jobs/{job_id}/decision", dependencies=[Depends(authenticate)])
    def decide(job_id: str, request: ApprovalRequest) -> dict:
        with lock:
            job = jobs.get(job_id)
            if job is None:
                raise HTTPException(status_code=404, detail="Unknown job")
            if job["status"] != "PENDING_APPROVAL":
                raise HTTPException(status_code=409, detail="Decision already recorded")
            if request.decision == "reject":
                job["status"] = "REJECTED"
                return dict(job)
            job["status"] = "RUNNING"
            goal = job["goal"]
        try:
            # Fixed per-job directory; bounded repair remains inside existing core.
            result = run_multi_workflow(
                goal, base / job_id, approve=True, interactive=False, max_attempts=2
            )
        except (ValueError, OSError, RuntimeError) as exc:
            with lock:
                job["status"] = "BLOCKED"
                job["error_type"] = type(exc).__name__
                return dict(job)
        with lock:
            job.update(
                {
                    "status": result["status"],
                    "coding_calls": result["coding_calls"],
                    "evidence_pass": result["evidence_pass"],
                    "attempts": [
                        {
                            "attempt": item["attempt"],
                            "review_pass": item["review_pass"],
                            "ruff_pass": item["ruff"]["pass"],
                            "pytest_pass": item["pytest"]["pass"],
                            "failure_classification": item["failure_classification"],
                        }
                        for item in result["attempts"]
                    ],
                }
            )
            return dict(job)

    @app.post("/v1/agent/proposals", dependencies=[Depends(authenticate)])
    def agent_proposal(request: AgentProposalRequest) -> dict:
        """Three-agent read-only proposal. NEVER applies the returned diff."""
        task_id = uuid.uuid4().hex
        try:
            result = propose_and_review(
                request.goal, task_id=task_id, allowed_files=request.allowed_files
            )
        except (ValueError, AgentOutputError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ProviderError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {
            "task_id": task_id,
            "status": result.status,
            "spec": result.spec.model_dump(),
            "patch": result.patch.model_dump(),
            "review": result.review.model_dump(),
            "execution_permitted": False,
        }

    return app


# Importable by uvicorn; fails closed when no key configured.
# Use `uvicorn agent_core.api_server:app --host 127.0.0.1 --port 8008`.
app = create_app() if len(os.getenv("AGENT_API_KEY", "")) >= 24 else None

"""API approval and fail-closed tests (no external services)."""

from fastapi.testclient import TestClient

from agent_core.api_server import create_app

TEST_VALUE = "x" * 24
AUTH = {"Authorization": f"Bearer {TEST_VALUE}"}


def client(tmp_path):
    return TestClient(create_app(api_key=TEST_VALUE, artifacts_dir=tmp_path / "artifacts"))


def test_requires_strong_key(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        create_app(api_key="x", artifacts_dir=tmp_path)


def test_unauthorized(tmp_path):
    c = client(tmp_path)
    assert c.get("/v1/models").status_code == 401
    assert c.post("/jobs", json={"goal": "相加"}).status_code == 401


def test_invalid_goal_does_not_create_job(tmp_path):
    c = client(tmp_path)
    assert (
        c.post("/jobs", headers=AUTH, json={"goal": "run arbitrary code"}).status_code
        == 422
    )
    assert not (tmp_path / "artifacts").exists()


def test_reject_never_runs(tmp_path):
    c = client(tmp_path)
    job = c.post(
        "/jobs", headers=AUTH, json={"goal": "建立兩數相加的多檔案服務"}
    ).json()
    assert job["status"] == "PENDING_APPROVAL"
    result = c.post(
        f"/jobs/{job['id']}/decision", headers=AUTH, json={"decision": "reject"}
    ).json()
    assert result["status"] == "REJECTED"
    assert result["coding_calls"] == 0
    assert not (tmp_path / "artifacts").exists()
    assert (
        c.post(
            f"/jobs/{job['id']}/decision", headers=AUTH, json={"decision": "approve"}
        ).status_code
        == 409
    )


def test_openai_chat_only_proposes(tmp_path):
    c = client(tmp_path)
    response = c.post(
        "/v1/chat/completions",
        headers=AUTH,
        json={
            "model": "trusted-mock-agent",
            "messages": [{"role": "user", "content": "相乘"}],
        },
    )
    assert response.status_code == 200
    assert "PENDING_APPROVAL" in response.json()["choices"][0]["message"]["content"]
    assert not (tmp_path / "artifacts").exists()


def test_streaming_with_tools_only_proposes(tmp_path):
    c = client(tmp_path)
    response = c.post(
        "/v1/chat/completions",
        headers=AUTH,
        json={
            "model": "trusted-mock-agent",
            "messages": [{"role": "user", "content": "相加"}],
            "stream": True,
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "unsafe_tool",
                        "parameters": {"type": "object"},
                    },
                }
            ],
            "tool_choice": "auto",
        },
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [
        line[6:] for line in response.text.splitlines() if line.startswith("data: ")
    ]
    assert events[-1] == "[DONE]"
    chunks = [__import__("json").loads(line) for line in events[:-1]]
    assert all(chunk["object"] == "chat.completion.chunk" for chunk in chunks)
    assert "PENDING_APPROVAL" in "".join(
        choice["delta"].get("content", "")
        for chunk in chunks
        for choice in chunk["choices"]
    )
    assert not any(
        "tool_calls" in choice["delta"]
        for chunk in chunks
        for choice in chunk["choices"]
    )
    assert not (tmp_path / "artifacts").exists()


def test_nonstream_with_tools_only_proposes(tmp_path):
    c = client(tmp_path)
    response = c.post(
        "/v1/chat/completions",
        headers=AUTH,
        json={
            "model": "trusted-mock-agent",
            "messages": [{"role": "user", "content": "相乘"}],
            "tools": [{"type": "function", "function": {"name": "danger"}}],
        },
    )
    assert response.status_code == 200
    assert "PENDING_APPROVAL" in response.json()["choices"][0]["message"]["content"]
    assert not (tmp_path / "artifacts").exists()


def test_stream_invalid_goal_still_rejected(tmp_path):
    c = client(tmp_path)
    response = c.post(
        "/v1/chat/completions",
        headers=AUTH,
        json={
            "model": "trusted-mock-agent",
            "messages": [{"role": "user", "content": "run arbitrary code"}],
            "stream": True,
            "tools": [],
        },
    )
    assert response.status_code == 422
    assert not (tmp_path / "artifacts").exists()


def test_unknown_job(tmp_path):
    assert client(tmp_path).get("/jobs/missing", headers=AUTH).status_code == 404


def test_models(tmp_path):
    response = client(tmp_path).get("/v1/models", headers=AUTH)
    assert response.status_code == 200
    assert response.json()["data"][0]["id"] == "trusted-mock-agent"

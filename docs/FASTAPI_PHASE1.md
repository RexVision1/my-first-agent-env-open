# Phase 1 — FastAPI + Open WebUI adapter

**Scope:** local, trusted-mock, synchronous MVP. No daemon, PyTorch, Telegram, arbitrary code execution, token streaming, or hidden chain-of-thought disclosure.

## A. Install dependencies (PowerShell, project root)

```powershell
.\.venv\Scripts\python.exe -m pip install "fastapi>=0.115,<1" "uvicorn>=0.30,<1" "httpx>=0.27,<1"
```

## B. Copy files

- `agent_core/api_server.py` → same relative path in project
- `tests/test_api_server.py` → same relative path in project
- `docs/FASTAPI_PHASE1.md` → same relative path in project

## C. Configure and run local server

```powershell
$env:AGENT_API_KEY = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe -m uvicorn agent_core.api_server:app --host 127.0.0.1 --port 8008
```

Keep this terminal running. In a **second PowerShell terminal** set `$env:AGENT_API_KEY` to the same value, then:

```powershell
$h = @{ Authorization = "Bearer $env:AGENT_API_KEY" }
Invoke-RestMethod http://127.0.0.1:8008/v1/models -Headers $h
$job = Invoke-RestMethod http://127.0.0.1:8008/jobs -Method Post -Headers $h -ContentType 'application/json' -Body '{"goal":"建立兩數相加的多檔案服務"}'
$job
Invoke-RestMethod "http://127.0.0.1:8008/jobs/$($job.id)/decision" -Method Post -Headers $h -ContentType 'application/json' -Body '{"decision":"reject"}'
```

For an **approved** test create a NEW job, then post `{"decision":"approve"}`. The approval request is synchronous and may take several seconds while Ruff/pytest run. Observe `attempts`, `evidence_pass`, and `status`. Never reuse a rejected job.

## D. Open WebUI

Configure an OpenAI-compatible provider with Base URL `http://127.0.0.1:8008/v1` and the same API key, **only if Open WebUI runs on the same host/network namespace**. If Open WebUI is in Docker, `127.0.0.1` refers to the container; use an appropriately secured Docker host route instead, with auth and network restrictions. Select model `trusted-mock-agent`.

A chat message **only proposes** a job and returns its ID. Approval is intentionally out-of-band via `POST /jobs/{id}/decision`; Open WebUI does not automatically gain execution rights. No streaming support in Phase 1; disable streaming in client if possible. This is a compatibility prototype, not a fully tested Open WebUI integration.

## E. Verify

```powershell
.\.venv\Scripts\python.exe -m ruff check agent_core tests
.\.venv\Scripts\python.exe -m ruff format --check agent_core tests
.\.venv\Scripts\python.exe -m pytest -q tests/test_api_server.py
.\.venv\Scripts\python.exe -m agent_core.checks
```

Do not claim new test totals until run on the real Windows repository. **Do not commit** until all checks and the local API demo pass.

## Security caveats

- Bearer key authenticates both proposing and approving. **Use a distinct human-only approval credential/role before exposing this API to other users or an LLM-connected frontend.** For now, restrict to one trusted local operator.
- In-memory jobs are lost on restart; no persistent queue, expiry, rate limiter, or daemon. At most 100 jobs per process.
- No raw traceback, subprocess output, or absolute sandbox path is returned to clients. No CORS enabled by default.
- `sandbox_path` and bounded repair from the existing core remain authoritative. This is **not** OS isolation. Do not bind `0.0.0.0` or expose to the Internet.
- OpenAI-compatible `/v1/chat/completions` provides a job proposal, not a real LLM response or internal reasoning trace.

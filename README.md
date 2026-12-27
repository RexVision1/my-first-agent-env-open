# Agent Sandbox

A deterministic, offline trusted-mock agent proof of concept with explicit approval gates, allowlisted tools, local file evidence, and SHA-256 integrity checks. It supports a narrow set of report and arithmetic tasks; it is **not** an operating-system or container security boundary.

## What this clean copy contains

- `agent_core/`: offline planners, execution engine, approval workflow, mock coding/review agents, multi-file contracts, evidence verification, model adapters, demos, and a local FastAPI facade.
- `tests/`: pytest tests for the core, API, approval, sandbox, remote-adapter parsing (with mocked network), and evidence integrity.
- `docs/`: `MVP_SETUP.md`, `PORTABLE_SETUP.md`, and `FASTAPI_PHASE1.md` contain platform-specific setup and API examples.
- `examples/`: mock configuration, loopback Ollama configurations, and a JSON evidence contract.
- `scripts/verify-agent.ps1`: Windows PowerShell wrapper for Ruff and pytest.
- `LICENSE`: Apache License 2.0.

`pyproject.toml` contains Ruff and pytest configuration, not a project dependency list or lock file. There is no `requirements.txt`.

## Requirements and installation

For the full source tree, use **Python 3.14** as recommended by `docs/PORTABLE_SETUP.md`; `pyproject.toml` sets Ruff's target to `py314`. The older README's Python 3.11+ statement does not cover every module because some files use newer exception syntax. Install development tools in a project-local virtual environment.

macOS or Linux:

```sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install pytest ruff
```

Windows PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install pytest ruff
```

The optional local API described in `docs/FASTAPI_PHASE1.md` additionally requires FastAPI, Uvicorn, and httpx:

```sh
python -m pip install "fastapi>=0.115,<1" "uvicorn>=0.30,<1" "httpx>=0.27,<1"
```

No dependencies were installed during this documentation update.

## Offline checks and demonstrations

Run these commands from the repository root. Use a fresh output directory for each demonstration; existing files are deliberately not overwritten.

### Core checks

```sh
python -m agent_core.checks
```

This runs `ruff check agent_core tests` followed by `pytest -rs -q`, stopping at the first failure. The equivalent direct commands are:

```sh
python -m ruff check agent_core tests
python -m ruff format --check agent_core tests
python -m pytest -q
```

On Windows, use `.\.venv\Scripts\python.exe` and `.\.venv\Scripts\ruff.exe` as shown in `scripts/verify-agent.ps1`.

### Basic offline workflows

`mock_agent` requires `--root` to be an existing directory; create a fresh directory first (for example, `mkdir -p ./mock-sandbox`). The other commands create or validate their own output paths as described below.

```sh
python -m agent_core.mock_agent --prompt '建立報告：Hello' --root ./mock-sandbox
python -m agent_core.workflow --prompt '建立雙步驟報告：hello' --root .
python -m agent_core.mvp --prompt '建立驗證報告：Hello' --root ./mvp-sandbox
python -m agent_core.master_showcase --scenario all --output ./showcase-artifacts
```

`mock_agent` writes `output/mock-agent-report.txt`; `workflow` writes a report and JSON manifest; `mvp` writes `output/engine-report.txt` and `output/engine-report.sha256`. The master showcase runs the `pass`, `reject`, `repair`, and `tamper` scenarios and needs Ruff and pytest for its coding workflows. Generated directories such as `output/`, `showcase-artifacts/`, `mvp-sandbox*/`, and `api-artifacts/` are ignored by `.gitignore`.

A read-only evidence contract can be checked with:

```sh
python -m agent_core.runner --contract examples/task_contract.json --root ./your-root
```

The example contract expects `output/report.txt` and `output/test-log.txt` beneath the selected root; it does not create them.

## Configuration

### Offline mock configuration

`examples/mvp_config.json` contains `{"provider":"mock"}`. The default `mock` provider needs no API key and makes no model network request. Other accepted configuration fields are `provider`, `model`, `endpoint`, `timeout`, and `think`; unknown fields are rejected. Remote providers are experimental and are not a reason to disable the local approval/evidence gates.

### Optional remote adapters

- `provider: "openai"` requires `OPENAI_API_KEY` and uses the fixed OpenAI chat completions endpoint. Custom OpenAI endpoints are disabled in `mvp.py`.
- `provider: "ollama"` requires a model name and only permits the loopback endpoint `http://127.0.0.1:11434`. The example files `examples/ollama_deepseek.json` and `examples/ollama_qwen.json` show model, timeout, and `think` settings.
- `agent_core/model_providers.py` also provides loopback Ollama, opt-in Gemini advisory (`GEMINI_ADVISORY_ENABLED=1`, `GEMINI_API_KEY`, optional `GEMINI_MODEL`), and loopback MLX adapters on approved ports 8080/8081/8082. Role configuration can use `CHIEF_MODEL`, `CHIEF_BASE_URL`, `CODER_MODEL`, `CODER_BASE_URL`, `REVIEWER_MODEL`, and `REVIEWER_BASE_URL`.

Remote model output is parsed into the same restricted two-step report grammar; model-supplied commands, tools, and paths are not executed. Confirm authorization before any external call and never put credentials in JSON examples or README files.

### Local API server

`agent_core/api_server.py` requires `AGENT_API_KEY` with at least 24 characters. If the key is missing or too short, the module-level `app` is `None`; `create_app` also raises `ValueError` for a short key. A typical local command from `docs/FASTAPI_PHASE1.md` is:

```sh
python -m uvicorn agent_core.api_server:app --host 127.0.0.1 --port 8008
```

Set the same bearer key in the client environment. The API includes `/health`, `/v1/models`, `/v1/chat/completions`, `/jobs`, `/jobs/{id}`, `/jobs/{id}/decision`, and `/v1/agent/proposals`. Chat/proposal endpoints only create a job or a read-only proposal; execution requires a separate authenticated decision. The same key currently authenticates proposing and approving, so use it only for one trusted local operator. Jobs are in memory, capped at 100 per process, and lost on restart. There is no persistent queue, expiry, rate limiter, or default CORS configuration.

`docs/FASTAPI_PHASE1.md` describes Phase 1 as having no streaming, while the current `api_server.py` contains a streaming response implementation. Treat streaming and Open WebUI integration as prototypes and verify them with the actual client; do not assume the document and implementation are identical.

## Tests

The test configuration uses `testpaths = ["tests"]`. The full suite requires the development dependencies and, for API tests, FastAPI/httpx. Network calls in the remote-adapter tests are mocked; the tests do not require live model services.

Run:

```sh
python -m pytest -q
python -m ruff check agent_core tests
python -m ruff format --check agent_core tests
```

Or use `python -m agent_core.checks` / `scripts/verify-agent.ps1` on Windows. In the current environment (Python 3.15.3), `python3 -m pytest -q` failed with `No module named pytest`, and `python3 -m agent_core.checks` failed with `No module named ruff`; the complete suite was therefore not run. Two standard-library-only smoke checks (`agent_core.mock_agent` and `agent_core.workflow`) were run in temporary directories and both returned `complete`.

## Common errors

- `No module named pytest` or `No module named ruff`: install the development dependencies in the active environment.
- `AGENT_API_KEY must contain at least 24 characters` or a server that does not start: set a sufficiently long local key; do not commit it.
- `Unsupported task`, an ambiguous goal, or a goal containing both addition and multiplication: use one of the finite mock task grammars.
- `Sandbox already exists`, `Output already exists`, or a second run blocking overwrite: choose a fresh root/output directory.
- `Sandbox root escapes workspace`, symlink errors, or unsafe evidence paths: keep the root inside the current workspace and do not use symlinked output paths.
- Remote planner errors such as missing model/key, non-loopback Ollama endpoint, HTTP error, invalid JSON, or an unsafe model plan: check the adapter configuration and authorization; the local parser blocks unsafe output.
- `Evidence Integrity: FAIL`, `EVIDENCE_TAMPERED`, `EVIDENCE_MISSING`, or `EVIDENCE_INVALID`: inspect the manifest, hashes, and artifacts; a previous successful run does not prove current integrity.
- Python-version/syntax errors in newer modules: use the Python 3.14 setup documented for the full tree rather than assuming an older interpreter is sufficient.

## License and third-party notices

The project license is **Apache License 2.0**; see `LICENSE`.

Third-party packages retain their own licenses and notices. The development/API dependencies commonly distributed are pytest and Ruff (MIT), FastAPI and pydantic (MIT), Uvicorn and httpx (BSD-3-Clause); verify the exact installed distribution metadata and transitive dependencies before redistribution. External OpenAI, Gemini, Ollama, and MLX services have separate terms, model licenses, and data-handling conditions. No model weights, API keys, datasets, transcripts, media, or other sensitive material are included in this clean copy.

## Limitations and safety

This is a trusted-mock MVP, not a general AI agent or a security sandbox. It does not provide arbitrary shell execution, persistent job storage, OS isolation, factual correctness verification, or safe handling of untrusted code. Approval is fail-closed, but the same API key currently covers both proposing and approving. Keep the server on loopback, use a fresh sandbox for each run, review generated artifacts, and keep credentials, personal data, datasets, media, transcripts, database dumps, packet captures, and other sensitive material out of the project.

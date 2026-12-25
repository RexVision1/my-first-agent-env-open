# Portable Agent MVP

Requires Python 3.11+ (recommended 3.13/3.14), pytest and Ruff for development.
The existing project modules (`agent_core.planner`, `gated`, `engine`, `evidence`, `contracts`) are required.

## Windows PowerShell

```powershell
.\.venv\Scripts\python.exe -m agent_core.checks
.\.venv\Scripts\python.exe -m agent_core.mvp --prompt "建立驗證報告：Hello" --root .\mvp-sandbox
$LASTEXITCODE
```

## macOS Terminal

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install pytest ruff
./.venv/bin/python -m agent_core.checks
./.venv/bin/python -m agent_core.mvp --prompt '建立驗證報告：Hello' --root ./mvp-sandbox
```

Create `mvp-sandbox` before running. A second run will be blocked because the output already exists.
The default `mock` mode is fully offline. A separate JSON config can explicitly select `openai` or `ollama`, but **remote adapters are experimental and untested against live services**. The OpenAI adapter uses `OPENAI_API_KEY` environment variable and sends the prompt to the external API; confirm authorization first. Ollama only connects to `127.0.0.1:11434`.

Example config (do not commit secrets): `{"provider":"ollama","model":"<installed-model>"}`.

No arbitrary shell execution or model-supplied file paths. Remote model output is converted into the same restricted MockPlanner grammar. The only allowed output files are `output/engine-report.txt` and `output/engine-report.sha256` inside the chosen root. Evidence checks do not prove factual correctness. This is an MVP, not a security sandbox for malicious code.

Do not upload company data or secrets to GitHub. Do not commit `.venv`, generated outputs, ZIP archives or API keys.

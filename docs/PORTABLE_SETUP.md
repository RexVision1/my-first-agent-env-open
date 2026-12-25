# Windows / macOS local development

Use Python 3.14 (matching the existing `pyproject.toml`) and a project-local virtual environment.

Windows PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install pytest ruff
.\.venv\Scripts\python.exe -m agent_core.checks
.\.venv\Scripts\python.exe -m agent_core.workflow --prompt "建立雙步驟報告：hello" --root .
```

macOS Terminal (install Python 3.14 first):

```sh
python3.14 -m venv .venv
./.venv/bin/python -m pip install pytest ruff
./.venv/bin/python -m agent_core.checks
./.venv/bin/python -m agent_core.workflow --prompt '建立雙步驟報告：hello' --root .
```

Use a fresh output directory for each demo. The workflow refuses to overwrite existing files.

Do not commit `.venv/`, `output/`, ZIP archives, API keys or secrets. A Windows symlink test may skip if the OS disallows symlink creation; this does not prove symlink safety. The same source code is intended to work on both platforms, but macOS execution must be independently tested on a Mac.

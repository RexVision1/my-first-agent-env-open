# Agent Sandbox

A deterministic, offline trusted-mock agent proof of concept. It supports predefined add and multiply tasks and is not an operating-system or container security boundary.

## Installation

Python 3.11 or newer is required. Run these commands from the project root.

### macOS or Linux

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install pytest ruff
```

### Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install pytest ruff
```

## Usage

Run the offline checks:

```sh
python -m agent_core.checks
```

On Windows PowerShell, use `.\.venv\Scripts\python.exe` instead of `python`.

Run the complete demonstration in a new output directory:

```sh
python -m agent_core.master_showcase --scenario all --output ./showcase-artifacts
```

Use a fresh output directory for each run. Review generated files before using them, and keep credentials, personal data, datasets, media, transcripts, database dumps, packet captures, and other sensitive material out of the project.

"""Cross-platform agent MVP: explicit planner selection and evidence-gated execution."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib import error, request

from agent_core.plan_output_schema import get_plan_output_schema
from agent_core.plan_schema import parse_model_plan
from agent_core.planner import MockPlanner, PlannedTask, execute_prompt


def validate_sandbox_root(root: Path, workspace: Path) -> Path:
    """Require the sandbox to remain inside the trusted workspace."""
    workspace = workspace.resolve(strict=True)

    if not workspace.is_dir():
        raise ValueError("Workspace must be a directory")

    if not isinstance(root, Path):
        raise ValueError("Sandbox root must be a Path")

    candidate = root.absolute()

    # Reject symlinks in existing path components, not just the final root.
    for component in (candidate, *candidate.parents):
        if component.is_symlink():
            raise ValueError("Sandbox path contains a symlink")

    resolved = candidate.resolve(strict=False)

    if not resolved.is_relative_to(workspace):
        raise ValueError("Sandbox root escapes workspace")

    if resolved == workspace:
        raise ValueError("Sandbox root must be a workspace subdirectory")

    if resolved.exists() and not resolved.is_dir():
        raise ValueError("Sandbox root must be a directory")

    return resolved


class Planner(Protocol):
    def plan(self, prompt: str) -> PlannedTask: ...


@dataclass(frozen=True)
class ModelSettings:
    provider: str = "mock"
    model: str = ""
    endpoint: str = ""
    timeout: int = 20
    think: bool = False


def settings_from_file(path: Path) -> ModelSettings:
    """Read settings without making network requests or reading secrets from files."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Configuration must be a JSON object")
    allowed = {"provider", "model", "endpoint", "timeout", "think"}
    if set(raw) - allowed:
        raise ValueError("Unknown configuration fields")
    provider = raw.get("provider", "mock")
    if provider not in {"mock", "openai", "ollama"}:
        raise ValueError("Unknown model provider")
    model = raw.get("model", "")
    endpoint = raw.get("endpoint", "")
    timeout = raw.get("timeout", 20)
    think = raw.get("think", False)
    if type(think) is not bool:
        raise ValueError("think must be a boolean")
    if provider != "ollama" and think:
        raise ValueError("think is only supported for Ollama")
    if not isinstance(model, str) or not isinstance(endpoint, str):
        raise ValueError("Model and endpoint must be strings")
    if type(timeout) is not int or not 1 <= timeout <= 120:
        raise ValueError("Timeout must be between 1 and 120 seconds")
    if provider == "mock" and (model or endpoint):
        raise ValueError("Mock mode must not configure a remote model")
    if provider != "mock" and not model:
        raise ValueError("Model name required")
    return ModelSettings(provider, model, endpoint, timeout, think)


class RemotePlanner:
    """Experimental adapter: remote model proposes text, local parser controls tools.

    Only the exact offline supported task grammar is accepted. No model-proposed
    tool names, paths or commands are executed. Network is opt-in only.
    """

    def __init__(self, settings: ModelSettings):
        self.settings = settings

    def plan(self, prompt: str) -> PlannedTask:
        if not prompt.strip() or len(prompt) > 4000:
            raise ValueError("Invalid prompt length")
        if self.settings.provider == "openai":
            key = os.environ.get("OPENAI_API_KEY", "")
            if not key:
                raise ValueError("OPENAI_API_KEY is not configured")
            if self.settings.endpoint:
                raise ValueError("Custom OpenAI endpoints are disabled")
            url = "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {key}"}
            payload = {
                "model": self.settings.model,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "restricted_report_plan",
                        "strict": True,
                        "schema": get_plan_output_schema(),
                    },
                },
                "messages": [
                    {"role": "system", "content": _INSTRUCTION},
                    {"role": "user", "content": prompt},
                ],
            }
        elif self.settings.provider == "ollama":
            if self.settings.endpoint not in {"", "http://127.0.0.1:11434"}:
                raise ValueError("Only loopback Ollama is allowed")
            url = "http://127.0.0.1:11434/api/chat"
            headers = {}
            payload = {
                "model": self.settings.model,
                "stream": False,
                "format": get_plan_output_schema(),
                "think": self.settings.think,
                "options": {
                    "temperature": 0,
                },
                "messages": [
                    {"role": "system", "content": _INSTRUCTION},
                    {"role": "user", "content": prompt},
                ],
            }
        else:
            raise ValueError("Remote planner requires explicit provider")
        data = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.settings.timeout) as response:
                if response.status != 200:
                    raise ValueError("Model returned non-success status")
                body = response.read(65537)
                if len(body) > 65536:
                    raise ValueError("Model response too large")
                if not body:
                    raise ValueError("Empty model response")
        except error.HTTPError as exc:
            raise ValueError(f"Model HTTP error: {exc.code}") from exc
        except (error.URLError, TimeoutError, OSError) as exc:
            raise ValueError("Model connection failed") from exc
        try:
            response_json = json.loads(body)
            if self.settings.provider == "openai":
                text = response_json["choices"][0]["message"]["content"]
            else:
                text = response_json["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Empty model content")
            if len(text.encode("utf-8")) > 16384:
                raise ValueError("Model plan too large")
            return parse_model_plan(text)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid model response") from exc


_INSTRUCTION = """
You are a restricted report-planning assistant.

Return ONLY a valid JSON object.
Do not include Markdown, explanations, or code fences.

Required JSON structure:

{
  "steps": [
    {
      "id": "report",
      "tool": "write_report",
      "arguments": {"content": "Report content"},
      "depends_on": []
    },
    {
      "id": "digest",
      "tool": "write_digest",
      "arguments": {},
      "depends_on": ["report"]
    }
  ]
}

Rules:
- Only handle requests to create a verification report.
- The report content must be between 1 and 2000 characters.
- Do not add extra fields or steps.
- Do not propose paths, commands, or additional tools.
- The digest step must depend on the report step.
- If the request is unsupported, return {"steps": []}.
"""


def run(prompt: str, root: Path, settings: ModelSettings) -> dict:
    """Use the existing vetted local execution and evidence gate."""
    if settings.provider == "mock":
        planner: Planner = MockPlanner()
    elif settings.provider in {"openai", "ollama"}:
        planner = RemotePlanner(settings)
    else:
        return {"status": "blocked", "reason": "Unknown provider"}
    try:
        return execute_prompt(prompt, root, planner=planner)
    except (ValueError, OSError) as exc:
        return {"status": "blocked", "reason": str(exc), "steps": [], "evidence": []}


def main() -> int:
    parser = argparse.ArgumentParser(description="Portable evidence-gated agent MVP")
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--root", type=Path, default=Path("mvp-sandbox"))
    parser.add_argument("--config", type=Path, default=None)
    args = parser.parse_args()
    try:
        settings = settings_from_file(args.config) if args.config else ModelSettings()
        workspace = Path.cwd()
        root = validate_sandbox_root(args.root, workspace)
        result = run(args.prompt, root, settings)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        result = {"status": "blocked", "reason": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())

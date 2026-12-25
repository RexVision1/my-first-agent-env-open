"""Portable offline planner CLI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from agent_core.planner import execute_prompt


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    result = execute_prompt(args.prompt, args.root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())

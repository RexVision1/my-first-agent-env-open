"""Cross-platform Ruff and pytest entry point: python -m agent_core.checks."""

import subprocess
import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    commands = (
        [sys.executable, "-m", "ruff", "check", "agent_core", "tests"],
        [sys.executable, "-m", "pytest", "-rs", "-q"],
    )
    for command in commands:
        result = subprocess.run(command, cwd=root, check=False)
        if result.returncode != 0:
            return result.returncode
    print("PASS portable agent checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())

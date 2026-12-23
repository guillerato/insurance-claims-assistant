"""Claude Code Stop hook: lint, format check and type check before Claude ends a turn.

pytest is left out on purpose: with test-first work Claude may stop with failing tests for
review. pytest runs in the verification step and in /ship-issue.

Exit codes (Claude Code hook contract):
- 0: nothing changed in the working tree, or every check passed.
- 2: a check failed; stderr goes back to Claude, which keeps working.
- 0 with a JSON `systemMessage` on stdout: a check failed again after a blocked stop
  (`stop_hook_active`). The message is shown to the user and Claude stops, so an unfixable
  failure cannot loop forever.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

CHECKS: tuple[tuple[str, ...], ...] = (
    ("uv", "run", "ruff", "check", "."),
    ("uv", "run", "ruff", "format", "--check", "."),
    ("uv", "run", "mypy", "src", "tests", "evals", ".claude/hooks"),
)
OUTPUT_TAIL_LINES = 40


def _stop_hook_active(raw: str) -> bool:
    try:
        payload = json.loads(raw)
    except ValueError:
        return False
    return isinstance(payload, dict) and payload.get("stop_hook_active") is True


def _working_tree_dirty(project_dir: Path) -> bool:
    result = subprocess.run(
        ("git", "status", "--porcelain"),
        cwd=project_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    # If git itself fails, run the checks rather than skip them silently.
    return result.returncode != 0 or bool(result.stdout.strip())


def main() -> int:
    project_dir = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd()))
    already_blocked = _stop_hook_active(sys.stdin.read())

    if not _working_tree_dirty(project_dir):
        return 0

    for command in CHECKS:
        result = subprocess.run(
            command,
            cwd=project_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            output = (result.stdout + result.stderr).strip().splitlines()
            tail = "\n".join(output[-OUTPUT_TAIL_LINES:])
            message = f"Stop hook: `{' '.join(command)}` failed:\n{tail}"
            if already_blocked:
                print(json.dumps({"systemMessage": message}))
                return 0
            print(message, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

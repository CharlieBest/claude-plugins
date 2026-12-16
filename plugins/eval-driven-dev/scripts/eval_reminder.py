#!/usr/bin/env python3
"""PostToolUse(Write|Edit) hook: when a prompt, agent or eval file changes, remind Claude to run the evals."""
import json
import re
import sys

PROMPTY = re.compile(r"(prompts?/|system[_-]?prompt|\.prompt(\.md)?$|agents?/|/agent\.py$|guardrails|tools?\.py$|suites?/.*\.ya?ml$|evals?/.*\.ya?ml$)", re.I)


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    path = (event.get("tool_input") or {}).get("file_path", "")
    if not path or not PROMPTY.search(path.replace("\\", "/")):
        return 0
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "additionalContext": f"{path} affects LLM behaviour. Before telling the user the change is done, run /eval-driven-dev:eval "
                             "(or `evalh run` against the baseline) and report any regressions.",
    }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

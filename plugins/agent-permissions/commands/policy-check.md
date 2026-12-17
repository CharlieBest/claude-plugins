---
description: Dry-run a tool call or command against the agent-permissions policy and explain the decision
argument-hint: "<command or tool call> [as <agent>]"
allowed-tools: Bash(python3:*), Read
---

Explain how the agent-permissions policy treats: `$ARGUMENTS`

- If it looks like a shell command, check it as `--tool Bash --input '{"command": "..."}'`.
- If it names a file to read or write, use `--tool Read` or `--tool Write` with `{"file_path": "..."}`.
- If it's a URL, use `--tool WebFetch` with `{"url": "..."}`. If it's an MCP tool name, pass it as `--tool`.
- If it says "as <agent>", add `--agent <agent>`.
- If no argument was given, run `validate` and summarise the policy instead.

Run: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/policy.py" check --tool ... --input '...' [--agent ...]`

Report the decision first (ALLOW / ASK / DENY / PASS), then which rule decided it, in plain words. If the result looks wrong for what the user wants, propose the exact YAML change, and say where in the file it goes. Never edit the policy without the user's go-ahead: the policy protects itself with `write.ask`.

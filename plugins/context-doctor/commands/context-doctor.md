---
description: Audit this repo's CLAUDE.md, skills, agents, commands and hooks for bloat, conflicts and stale references, then offer fixes
argument-hint: "[path] [--max-tokens N]"
allowed-tools: Bash(python3:*), Read, Glob, Grep
---

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/context_doctor.py" $ARGUMENTS --json --fail-on never` (use `.` if no path was given).
2. Before reporting, **verify each high and medium finding** by opening the file. The checks are heuristics: a "stale path" might be an example, and a "conflict" might be scoped ("always X in tests, never X in prod"). Drop the false positives and say how many you dropped.
3. Report in this shape:

```
Context health: <score>/100. <one-line verdict>
Loaded every session: ~<tokens> tokens from <n> CLAUDE.md files

Fix first
1. <file:line> <problem in plain words> → <exact fix>
...
Worth tidying
- ...
```

4. Offer to apply the fixes. Follow the `context-hygiene` skill for how to rewrite CLAUDE.md content. Don't edit anything until the user says yes. Secrets (CD012) come first: tell the user to rotate the key, because removing it from the file doesn't un-leak it from git history.

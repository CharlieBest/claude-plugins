# context-doctor

A linter for your Claude Code setup. It scans `CLAUDE.md`/`AGENTS.md`, skills, subagents, slash commands and hooks, then reports what's bloated, contradictory, stale or broken, with a 0–100 score.

```
/plugin install context-doctor@charliebest-plugins
/context-doctor
```

| Check | Finds |
|---|---|
| CD001 | CLAUDE.md over the token budget (default 2,500 per file) |
| CD002 | The same rule repeated across nested CLAUDE.md files |
| CD003 | Conflicts: "always X" vs "never X", or two different package managers named |
| CD004 | Stale references: backticked paths that don't exist, broken skill links, "use npm" when the lockfile is pnpm |
| CD005 | `npm run x` / `make x` where the script or target doesn't exist |
| CD006 | Skills: missing or invalid name, vague or over-long description, no "when to use", huge body |
| CD007 | Duplicate skill or subagent names |
| CD008 | Subagents: no or weak description, review agents with unrestricted Bash |
| CD009 | Slash commands without a description |
| CD010 | Hooks: invalid settings JSON, unknown event names, missing or non-executable scripts, relative paths |
| CD011 | `@imports` that don't exist |
| CD012 | API keys, tokens or private keys in context files |

The `/context-doctor` command runs the scan, **verifies each finding by reading the file** (the checks are heuristics), then offers fixes following the **context-hygiene** skill.

## In CI
```yaml
- run: python3 plugins/context-doctor/scripts/context_doctor.py . --fail-on high
```
Standard library only. Exit code 1 when there's a finding at or above `--fail-on`. `--json` gives machine-readable output.

---
name: context-hygiene
description: How to write and slim down CLAUDE.md, AGENTS.md, skills and subagent definitions so Claude Code loads less and follows more. Use when fixing context-doctor findings, when a CLAUDE.md is long or contradictory, when Claude keeps ignoring a rule, or when asked to review or write a CLAUDE.md, skill description or subagent.
---

# Context hygiene

Everything in a root `CLAUDE.md` is paid for in every session. Every rule competes with every other rule. Aim for **short, true, specific**.

## What belongs in CLAUDE.md
- The commands to build, test, lint and run. They must match package.json, the Makefile or CI exactly. Run them to check.
- Non-obvious conventions Claude can't infer from the code, for example "money is integer pence", "never edit `generated/`", or "migrations need a down step".
- Where things live, but only when it isn't obvious from the folder names.
- Hard constraints with a reason: "Don't add dependencies without asking: we vendor for an air-gapped deploy."

## What doesn't
- Anything a linter, formatter or type checker already enforces. Configure the tool instead.
- Long how-tos and reference docs. Move them into a skill (loaded only when relevant) or a doc linked with `@docs/x.md` only if every session needs it.
- Generic advice ("write clean code", "be careful"). Delete it.
- Secrets, ever. Reference env var names instead.

## Rewriting rules so they're followed
- Make each rule one line, imperative, testable: "Run `pnpm test --filter api` after changing `services/api/`", not "Make sure things work".
- Resolve conflicts instead of stacking exceptions. If two rules disagree, decide, keep one, and scope it: "Use tabs in Go files; spaces everywhere else."
- Put directory-specific rules in that directory's `CLAUDE.md`, not the root.
- Keep a rule once. Duplicates across nested files drift apart over time.
- Give a reason when the rule seems arbitrary. Claude follows rules it understands more reliably.

## Skills
- `name`: lowercase-hyphen, the same as the folder.
- `description`: say **what it does and when to use it**, using the words users actually say (file types, tasks, phrases). This is the only part Claude sees before deciding to load the skill. Keep it under 1024 characters.
- The body holds the steps, and long reference material goes in linked files. Scripts handle anything deterministic.

## Subagents
- The description says when to delegate ("Use when reviewing a PR diff for security issues").
- Tools are the minimum needed. A reviewer gets `Read, Grep, Glob` and scoped Bash (e.g. `Bash(git diff:*)`), never write access.

## Hooks
- Use `"$CLAUDE_PROJECT_DIR"/path` in project settings, and `"${CLAUDE_PLUGIN_ROOT}"/path` in plugins.
- Make sure scripts exist and are executable, and handle bad input without crashing the session.
- Check event names against the docs. A typo means the hook silently never fires.

## When slimming a big CLAUDE.md
1. Run the real commands it lists and keep the ones that work.
2. Group the rest into three buckets: always needed (keep), sometimes needed (move to a skill or nested CLAUDE.md), and stale or generic (delete).
3. Show the user a diff and the token count before and after. Don't delete rules they wrote without confirming.

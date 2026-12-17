---
description: Create a starter agent-permissions policy for this project, then tailor it to the repo's real tools
allowed-tools: Bash(python3:*), Read, Glob, Edit
---

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/policy.py" init`. If a policy already exists, don't overwrite it: read it and skip to step 3.
2. Look at the project to tailor the starter policy:
   - Package manager and test commands (package.json scripts, Makefile, pyproject, go.mod, Cargo.toml). Add the safe, read-only or test commands to `bash.allow` (e.g. `npm test*`, `pytest*`, `go test*`, `cargo test*`).
   - Deploy and infrastructure tools (terraform, kubectl, helm, ansible, az, aws, gcloud). Their mutating commands go in `bash.ask`.
   - Secret files that exist here (`.env*`, `*.tfvars`, `credentials*.json`, `secrets/`). Make sure each is covered by `read.deny`.
   - Hosts the project legitimately needs (its API docs, package registries, its own staging URL). Add them to `network.allow`.
   - Subagents in `.claude/agents/`. Add a section for any that should be narrower than the main agent, for example review-only agents with `write.deny: ["**"]`.
3. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/policy.py" validate`, fix any error, then show the user a short summary: what's denied, what asks, what's auto-allowed.
4. Point out that `allow` skips Claude Code's normal permission prompt, so they should keep allow lists to read-only and test commands.

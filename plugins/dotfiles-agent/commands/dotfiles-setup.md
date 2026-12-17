---
description: Set up this machine from a dotfiles repo - propose a manifest if needed, explain the plan, link files with backups, then install missing tools with approval
argument-hint: "[repo path or git URL]"
allowed-tools: Bash(python3:*), Bash(git clone:*), Bash(git -C:*), Read, Glob, Write
---

Follow the `dotfiles-setup` skill. The CLI is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dotfiles.py"`.

1. **Get the repo.** If `$ARGUMENTS` is a git URL, ask before cloning it, then clone to `~/dotfiles` (or ask where). If it's a path, use it. If nothing was given, look for `~/dotfiles`, `~/.dotfiles` or `~/src/dotfiles`.
2. **Manifest.** If there's no `dotfiles.toml`, run `scan <repo>`, show the proposal and its warnings, and adjust it with the user (for example "nvim goes to ~/.config/nvim"). Write it only once they agree (`scan <repo> --write`, then edit).
3. **Plan.** Run `plan <repo>` and explain it in plain words, grouped like this:
   - **New links** (safe)
   - **Will replace**: for each one, show a short diff between the existing file and the repo version (`diff -u <target> <source>`, or a summary for folders) so nothing the user customised is lost by surprise
   - **Packages to install**, and **setup steps**: show the exact commands
4. **Apply.** Only after the user says yes: `apply <repo> --yes`. Report the backup folder and the undo command (`restore latest`).
5. **Packages and steps.** Offer to run the install commands one group at a time. Each one goes through the normal permission prompt, and you should never chain them into one big command. Never run a step whose command pipes a download into a shell without showing the URL and getting an explicit yes.
6. Finish with `doctor <repo>` and tell the user what to do next (open a new shell, sign in to tools, etc.).

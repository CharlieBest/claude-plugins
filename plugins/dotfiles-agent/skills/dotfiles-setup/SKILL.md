---
name: dotfiles-setup
description: Managing dotfiles and setting up new machines safely - a dotfiles.toml manifest (links, packages, steps), symlink layout, per-OS packages, keeping secrets out of dotfiles repos, machine-specific overrides, and undoing changes. Use when setting up a new laptop or server, organising a dotfiles repo, writing dotfiles.toml, or when shell or editor config is broken after linking.
---

# Dotfiles setup

`scripts/dotfiles.py` does the mechanical part. Your job is to **explain** each change and keep the user's existing config safe.

## Safety rules
- `plan` is read-only. Step `check` commands are shell commands from the repo, so they only run with `--run-checks`. Use that flag only for the user's own repo.
- `apply` only creates symlinks. Anything it replaces is moved to `~/.dotfiles-backup/<stamp>/`, and `restore latest` puts everything back.
- **Before replacing an existing file, show the diff.** A machine's local `.zshrc` often holds things the repo doesn't (work proxies, SDK paths).
- Packages and steps are never run by the script. Offer them to the user and run them one at a time with approval.
- Never put secrets in a dotfiles repo. That means SSH keys, `.aws/credentials`, tokens in `.npmrc` or `.netrc`, and `.env` files. `scan` warns about them. Use a password manager CLI, `pass`, or a git-ignored `~/.config/secrets.sh` that's sourced if present.

## Manifest (`dotfiles.toml` at the repo root)
See `examples/dotfiles.toml`. Keys:
- `[links]`: `"repo/path" = "~/target"`. Link whole folders for `~/.config/<app>` and single files for shell and git config.
- `[[packages]]`: `name`, plus `cmd` (how to detect it, for example ripgrep's command is `rg`), plus a per-manager name when it differs (`apt = "fd-find"`, `brew = "fd"`). Set a manager key to `""` to skip it there.
- `[[steps]]`: `name`, `check` (exit code 0 means already done) and `run`.

## Layout that ages well
```
dotfiles/
  dotfiles.toml
  shell/.zshrc  shell/.bashrc  shell/aliases.sh
  git/.gitconfig  git/.gitignore_global
  config/nvim/  config/starship.toml  config/ghostty/
  local/            # *.local files, git-ignored, sourced if present
```
- **Machine-specific overrides:** end shared files with `[ -f ~/.zshrc.local ] && source ~/.zshrc.local`. In `.gitconfig`, use `[includeIf "gitdir:~/work/"] path = ~/.gitconfig-work` for a work email.
- **OS differences:** branch in the shell on `$(uname)` instead of keeping two copies.
- Keep the repo's `README` to one command: clone, then `/dotfiles-setup` or `dotfiles.py apply`.

## When something breaks after linking
1. `dotfiles.py doctor` shows broken links and missing tools.
2. Open a new shell with tracing (`zsh -x` or `bash -x`) to find the failing line.
3. `dotfiles.py restore latest` gets back to how it was before.

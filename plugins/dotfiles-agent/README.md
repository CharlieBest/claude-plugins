# dotfiles-agent

Set up a new machine from your dotfiles repo, with Claude explaining every change before it happens, backups of anything it replaces, and one-command undo.

```
/plugin install dotfiles-agent@charliebest-plugins
/dotfiles-setup https://github.com/you/dotfiles
```

1. **Scan.** No manifest yet? `dotfiles.py scan` recognises common files (`.zshrc`, `.gitconfig`, `nvim/`, `starship.toml`…) and proposes a `dotfiles.toml`. It warns about anything that looks like secrets (SSH keys, `.aws`, `.netrc`).
2. **Plan (read-only).** Each link is shown as new, already OK, re-point, or **replace**. For replacements, Claude shows you the diff, so local tweaks aren't lost silently. Missing tools get the right install command for brew/apt/dnf/pacman/zypper/apk, and setup steps are listed. The repo's step check commands only run with `--run-checks`, so planning someone else's repo never executes their code.
3. **Apply.** It only creates symlinks. Anything replaced moves to `~/.dotfiles-backup/<stamp>/` along with a `restore.json` record.
4. **Install.** Claude offers the package and step commands one group at a time, each through the normal permission prompt.
5. **Undo / doctor.** `restore latest` puts every file and link back exactly as it was. `doctor` finds broken links, drift and missing tools.

```
$ dotfiles.py plan ~/dotfiles
## Links
 + create         ~/.config/nvim -> ~/dotfiles/config/nvim
 ! replace        ~/.zshrc -> ~/dotfiles/shell/.zshrc
     an existing file will be moved to the backup, then linked. Review the diff first
 = ok             ~/.gitconfig -> ~/dotfiles/git/.gitconfig
## Packages
 + install        ripgrep
     $ brew install ripgrep
```
Manifest format: [examples/dotfiles.toml](skills/dotfiles-setup/examples/dotfiles.toml). Standard library only (Python 3.11+ for `tomllib`). Link targets must be inside your home folder, and sources must be inside the repo.

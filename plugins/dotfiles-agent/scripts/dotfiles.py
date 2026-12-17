#!/usr/bin/env python3
"""dotfiles.py: set up a machine from a dotfiles repo, explaining every change, with backups and undo.

    dotfiles.py scan   [REPO]                 # no manifest yet? propose dotfiles.toml from what's in the repo
    dotfiles.py plan   [REPO] [--json]        # what would change and why (read-only)
    dotfiles.py apply  [REPO] [--yes]         # create symlinks, backing up anything replaced
    dotfiles.py restore [STAMP|latest]        # undo an apply from its backup
    dotfiles.py doctor [REPO]                 # broken or wrong links, missing tools

The manifest is REPO/dotfiles.toml:

    [links]                       # repo path = home path
    "zsh/.zshrc" = "~/.zshrc"
    "nvim" = "~/.config/nvim"

    [[packages]]                  # cmd = how to detect it; per-manager names when they differ
    name = "ripgrep"
    cmd = "rg"
    apt = "ripgrep"
    brew = "ripgrep"

    [[steps]]                     # extra setup, shown in the plan, never run by this script
    name = "Use zsh as the login shell"
    check = "test \"$SHELL\" = \"$(command -v zsh)\""
    run = "chsh -s $(command -v zsh)"

apply only ever creates symlinks and moves replaced files into ~/.dotfiles-backup/<stamp>/. Packages
and steps are listed as commands for a person (or Claude, with approval) to run. Standard library only (Python 3.11+).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

KNOWN = {  # file or folder in a dotfiles repo -> where it usually goes
    ".zshrc": "~/.zshrc", "zshrc": "~/.zshrc", ".bashrc": "~/.bashrc", "bashrc": "~/.bashrc",
    ".bash_profile": "~/.bash_profile", ".profile": "~/.profile", ".zprofile": "~/.zprofile",
    ".gitconfig": "~/.gitconfig", "gitconfig": "~/.gitconfig", ".gitignore_global": "~/.gitignore_global",
    ".vimrc": "~/.vimrc", "vimrc": "~/.vimrc", ".tmux.conf": "~/.tmux.conf", "tmux.conf": "~/.tmux.conf",
    ".inputrc": "~/.inputrc", ".editorconfig": "~/.editorconfig", ".npmrc": "~/.npmrc", ".curlrc": "~/.curlrc",
    "starship.toml": "~/.config/starship.toml", ".wezterm.lua": "~/.wezterm.lua",
}
CONFIG_DIRS = {"nvim", "alacritty", "kitty", "wezterm", "ghostty", "fish", "starship", "tmux", "zellij", "git",
               "htop", "btop", "lazygit", "karabiner", "i3", "sway", "hypr", "waybar", "rofi", "helix", "zed", "atuin", "mise"}
SECRET_NAMES = (".ssh", "id_rsa", "id_ed25519", ".aws", ".netrc", ".npmrc", ".pypirc", ".env", "credentials", ".gnupg", ".kube")
BACKUP_ROOT = "~/.dotfiles-backup"


class DotfilesError(ValueError):
    pass


@dataclass
class Step:
    kind: str     # link | package | step
    action: str   # create | ok | replace | relink | conflict | missing-source | install | run | done
    target: str
    source: str = ""
    why: str = ""
    command: str = ""


def home() -> Path:
    return Path(os.path.expanduser("~"))


def expand(p: str) -> Path:
    return Path(os.path.expanduser(p))


def load_manifest(repo: Path) -> dict:
    m = repo / "dotfiles.toml"
    if not m.exists():
        raise DotfilesError(f"no dotfiles.toml in {repo}. Run `dotfiles.py scan {repo}` to propose one")
    try:
        data = tomllib.loads(m.read_text())
    except tomllib.TOMLDecodeError as e:
        raise DotfilesError(f"dotfiles.toml: {e}") from e
    links = data.get("links") or {}
    for src, dst in links.items():
        if not isinstance(dst, str):
            raise DotfilesError(f"links.{src} must be a string path")
        if not os.path.expanduser(dst).startswith(str(home())):
            raise DotfilesError(f"links.{src} -> {dst}: targets must be inside your home directory")
        if ".." in Path(src).parts or Path(src).is_absolute():
            raise DotfilesError(f"links.{src}: sources must be relative paths inside the repo")
    return {"links": links, "packages": data.get("packages") or [], "steps": data.get("steps") or []}


def package_manager() -> str | None:
    for pm in ("brew", "apt-get", "dnf", "pacman", "zypper", "apk"):
        if shutil.which(pm):
            return pm
    return None


INSTALL = {"brew": "brew install {}", "apt-get": "sudo apt-get install -y {}", "dnf": "sudo dnf install -y {}",
           "pacman": "sudo pacman -S --needed {}", "zypper": "sudo zypper install -y {}", "apk": "sudo apk add {}"}
PM_KEY = {"apt-get": "apt"}


def plan(repo: Path, run_checks: bool = False) -> list[Step]:
    repo = repo.resolve()
    m = load_manifest(repo)
    out: list[Step] = []
    for src, dst in m["links"].items():
        s, t = repo / src, expand(dst)
        if not s.exists():
            out.append(Step("link", "missing-source", str(t), str(s), f"{src} isn't in the repo; fix the manifest"))
        elif t.is_symlink():
            cur = Path(os.readlink(t))
            cur = cur if cur.is_absolute() else (t.parent / cur)
            if cur.resolve() == s.resolve():
                out.append(Step("link", "ok", str(t), str(s), "already linked"))
            else:
                out.append(Step("link", "relink", str(t), str(s), f"currently points at {cur}; will point at the repo instead"))
        elif t.exists():
            same = t.is_file() and s.is_file() and t.read_bytes() == s.read_bytes()
            why = ("identical copy exists; it will be backed up and replaced with a link" if same else
                   f"an existing {'folder' if t.is_dir() else 'file'} will be moved to the backup, then linked. Review the diff first")
            out.append(Step("link", "replace", str(t), str(s), why))
        else:
            out.append(Step("link", "create", str(t), str(s), f"new symlink{' (creates ' + str(t.parent) + ')' if not t.parent.exists() else ''}"))
    pm = package_manager()
    for p in m["packages"]:
        if isinstance(p, str):
            p = {"name": p}
        name = p.get("name") or ""
        cmd = p.get("cmd", name)
        if shutil.which(cmd):
            out.append(Step("package", "ok", name, why=f"`{cmd}` is installed"))
            continue
        pkg = p.get(PM_KEY.get(pm, pm or ""), name) if pm else name
        if pkg is False or pkg == "":
            out.append(Step("package", "skip", name, why=f"not available for {pm}"))
            continue
        out.append(Step("package", "install", name, why=p.get("why", f"`{cmd}` not found"),
                        command=INSTALL[pm].format(pkg) if pm else f"(no package manager found: install {name} manually)"))
    for st in m["steps"]:
        check = st.get("check")
        # check commands come from the repo, so they only run when asked (--run-checks): plan stays read-only
        done = bool(check) and run_checks and subprocess.run(check, shell=True, capture_output=True, timeout=20).returncode == 0
        why = st.get("why") or ("check passed" if done else "not done yet" if (run_checks or not check) else f"not checked (check: {check}); pass --run-checks to test it")
        out.append(Step("step", "done" if done else "run", st.get("name", st.get("run", "")),
                        why=why, command="" if done else st.get("run", "")))
    return out


def apply(repo: Path, stamp: str | None = None) -> tuple[list[Step], Path | None]:
    steps = plan(repo)
    changes = [s for s in steps if s.kind == "link" and s.action in ("create", "replace", "relink")]
    if not changes:
        return steps, None
    stamp = stamp or time.strftime("%Y%m%d-%H%M%S")
    backup = expand(BACKUP_ROOT) / stamp
    record = {"stamp": stamp, "repo": str(repo.resolve()), "changes": []}
    for s in changes:
        t, src = Path(s.target), Path(s.source)
        entry = {"target": s.target, "source": s.source, "backup": None, "previous_link": None}
        if s.action == "replace":
            dest = backup / t.relative_to(home())
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(t), str(dest))
            entry["backup"] = str(dest)
        elif s.action == "relink":
            entry["previous_link"] = os.readlink(t)
            t.unlink()
        t.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(src, t)
        record["changes"].append(entry)
    backup.mkdir(parents=True, exist_ok=True)
    (backup / "restore.json").write_text(json.dumps(record, indent=2))
    return steps, backup


def restore(stamp: str = "latest") -> list[str]:
    root = expand(BACKUP_ROOT)
    stamps = sorted(d.name for d in root.iterdir() if (d / "restore.json").exists()) if root.exists() else []
    if not stamps:
        raise DotfilesError("no backups to restore")
    stamp = stamps[-1] if stamp == "latest" else stamp
    if stamp not in stamps:
        raise DotfilesError(f"no backup {stamp!r}; available: {', '.join(stamps)}")
    record = json.loads((root / stamp / "restore.json").read_text())
    done = []
    for c in reversed(record["changes"]):
        t = Path(c["target"])
        if t.is_symlink():
            t.unlink()
        elif t.exists():
            done.append(f"skipped {t}: it's no longer the link we created")
            continue
        if c["backup"]:
            shutil.move(c["backup"], str(t))
            done.append(f"restored {t} from backup")
        elif c["previous_link"]:
            os.symlink(c["previous_link"], t)
            done.append(f"re-pointed {t} at {c['previous_link']}")
        else:
            done.append(f"removed link {t}")
    (root / stamp / "restore.json").rename(root / stamp / "restored.json")
    return done


def scan(repo: Path) -> tuple[str, list[str]]:
    """Propose a manifest from the repo layout. Returns (toml text, warnings)."""
    repo = repo.resolve()
    links, warnings = {}, []
    for p in sorted(repo.rglob("*")):
        rel = p.relative_to(repo)
        if any(part in (".git", "node_modules") for part in rel.parts) or rel.name in ("dotfiles.toml", "README.md", "LICENSE", "install.sh", "Makefile"):
            continue
        if any(s in rel.name for s in SECRET_NAMES) and rel.name not in (".npmrc",):
            warnings.append(f"{rel} looks like it may hold secrets or keys. Don't commit it to a dotfiles repo")
            continue
        name = rel.name
        if name in KNOWN and str(rel) not in links and len(rel.parts) <= 2:
            links[str(rel)] = KNOWN[name]
        elif p.is_dir() and name in CONFIG_DIRS and not any(str(rel).startswith(k + "/") for k in links):
            parts = rel.parts
            if len(parts) == 1 or (len(parts) == 2 and parts[0] in (".config", "config")):
                links[str(rel)] = f"~/.config/{name}"
    lines = ["# Proposed by dotfiles.py scan. Review every line before running apply.", "", "[links]"]
    lines += [f'"{k}" = "{v}"' for k, v in links.items()] or ["# nothing recognised: add your own \"repo/path\" = \"~/target\" lines"]
    lines += ["", "# [[packages]]", '# name = "ripgrep"', '# cmd = "rg"', "", "# [[steps]]",
              '# name = "Set default shell to zsh"', '# check = "test \\"$SHELL\\" = \\"$(command -v zsh)\\""', '# run = "chsh -s $(command -v zsh)"']
    for k in links:
        if Path(k).name in (".gitconfig", "gitconfig"):
            txt = (repo / k).read_text(errors="replace") if (repo / k).is_file() else ""
            if "[user]" in txt and "email" in txt:
                warnings.append(f"{k} contains your name/email: fine for personal machines; use an includeIf for work machines")
    return "\n".join(lines) + "\n", warnings


def doctor(repo: Path, run_checks: bool = False) -> list[str]:
    issues = []
    for s in plan(repo, run_checks):
        if s.kind == "link" and s.action != "ok":
            issues.append(f"{s.target}: {s.action} ({s.why})")
        if s.kind == "package" and s.action == "install":
            issues.append(f"missing tool {s.target}: {s.command}")
    for p in home().iterdir():
        if p.is_symlink() and not p.exists():
            issues.append(f"broken symlink {p} -> {os.readlink(p)}")
    return issues


def render(steps: list[Step]) -> str:
    icon = {"create": "+", "replace": "!", "relink": "~", "ok": "=", "missing-source": "x", "conflict": "x",
            "install": "+", "run": ">", "done": "=", "skip": "-"}
    out = [f"Machine: {platform.system()} {platform.machine()}, package manager: {package_manager() or 'none found'}", ""]
    for kind, title in (("link", "Links"), ("package", "Packages"), ("step", "Setup steps")):
        items = [s for s in steps if s.kind == kind]
        if not items:
            continue
        out.append(f"## {title}")
        for s in items:
            src = f" -> {s.source}" if s.source else ""
            out.append(f" {icon.get(s.action, '?')} {s.action:<14} {s.target}{src}\n     {s.why}" + (f"\n     $ {s.command}" if s.command else ""))
        out.append("")
    changes = sum(1 for s in steps if s.action in ("create", "replace", "relink"))
    out.append(f"{changes} link change(s); apply backs up anything replaced to {BACKUP_ROOT}/<stamp>/ and can be undone with restore.")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Dotfiles setup with explanations, backups and undo")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("scan", "plan", "apply", "doctor"):
        p = sub.add_parser(name)
        p.add_argument("repo", nargs="?", default=".")
        p.add_argument("--json", action="store_true")
        if name in ("plan", "doctor"):
            p.add_argument("--run-checks", action="store_true", help="run the manifest's step check commands (they're shell commands from the repo)")
        if name == "apply":
            p.add_argument("--yes", action="store_true", help="don't ask for confirmation")
        if name == "scan":
            p.add_argument("--write", action="store_true", help="write dotfiles.toml if there isn't one")
    r = sub.add_parser("restore")
    r.add_argument("stamp", nargs="?", default="latest")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "scan":
            text, warnings = scan(Path(a.repo))
            print(text)
            for w in warnings:
                print(f"warning: {w}", file=sys.stderr)
            if a.write:
                m = Path(a.repo) / "dotfiles.toml"
                if m.exists():
                    raise DotfilesError(f"{m} exists; not overwriting")
                m.write_text(text)
                print(f"wrote {m}", file=sys.stderr)
        elif a.cmd == "plan":
            steps = plan(Path(a.repo), a.run_checks)
            print(json.dumps([asdict(s) for s in steps], indent=2) if a.json else render(steps))
        elif a.cmd == "apply":
            steps = plan(Path(a.repo))
            if not a.yes:
                print(render(steps))
                if input("\nApply the link changes above? [y/N] ").strip().lower() != "y":
                    print("Nothing changed.")
                    return 0
            _, backup = apply(Path(a.repo))
            print(f"Done. Backup and undo record: {backup}" if backup else "Nothing to change: all links are already in place.")
            pending = [s for s in steps if s.action in ("install", "run")]
            if pending:
                print("\nStill to do (run these yourself, or ask Claude to with your approval):")
                for s in pending:
                    print(f"  $ {s.command}")
        elif a.cmd == "restore":
            for line in restore(a.stamp):
                print(line)
        elif a.cmd == "doctor":
            issues = doctor(Path(a.repo), a.run_checks)
            print("\n".join(issues) if issues else "All good: every link is in place and every tool is installed.")
            return 1 if issues else 0
    except DotfilesError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""PreToolUse(Bash) hook: block `git commit` / `git push` when the changes contain secrets.

Scans only *added* lines of what would be committed or pushed, and denies the tool call with the file and
line of each hit (values masked). Files listed in .gitleaksignore or matching ALLOWED_PATHS are skipped.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patterns import find_secrets  # noqa: E402

ALLOWED_PATHS = ["*.example", "*.sample", "*.md", "**/tests/fixtures/**", "**/testdata/**"]
GIT_COMMIT = re.compile(r"(?:^|[;&|]\s*|\s)git\s+(?:-C\s+\S+\s+)?commit\b")
GIT_PUSH = re.compile(r"(?:^|[;&|]\s*|\s)git\s+(?:-C\s+\S+\s+)?push\b")


def git(cwd: str, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=20)
    return r.stdout if r.returncode == 0 else ""


def diff_for(command: str, cwd: str) -> str:
    m = re.search(r"git\s+-C\s+(\S+)", command)
    if m:
        cwd = os.path.join(cwd, shlex.split(m.group(1))[0])
    if GIT_COMMIT.search(command):
        try:
            tokens = shlex.split(command)
        except ValueError:
            tokens = command.split()
        all_flag = any(t == "--all" or re.fullmatch(r"-[A-Za-z]*a[A-Za-z]*", t) for t in tokens)
        staged = git(cwd, "diff", "--cached", "-U0", "--no-color")
        return staged + (git(cwd, "diff", "-U0", "--no-color") if all_flag else "")
    if GIT_PUSH.search(command):
        upstream = git(cwd, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").strip()
        rng = f"{upstream}..HEAD" if upstream else "HEAD"
        return git(cwd, "log", "-p", "-U0", "--no-color", rng, "--") if upstream else git(cwd, "show", "-U0", "--no-color", "HEAD")
    return ""


def scan(diff: str, ignored: list[str]) -> list[tuple[str, int, str, str]]:
    hits, path, line_no = [], None, 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            p = line[4:].strip()
            path = p[2:] if p.startswith("b/") else (None if p == "/dev/null" else p)
            continue
        m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line)
        if m:
            line_no = int(m.group(1))
            continue
        if path and line.startswith("+") and not line.startswith("+++"):
            if not any(fnmatch.fnmatch(path, pat) for pat in ALLOWED_PATHS + ignored):
                for h in find_secrets(line[1:]):
                    hits.append((path, line_no, h.kind, h.masked()))
            line_no += 1
    return hits


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    if event.get("tool_name") != "Bash":
        return 0
    command = (event.get("tool_input") or {}).get("command", "")
    if not (GIT_COMMIT.search(command) or GIT_PUSH.search(command)):
        return 0
    cwd = event.get("cwd") or os.getcwd()
    ignore_file = os.path.join(cwd, ".gitleaksignore")
    ignored = [l.strip() for l in open(ignore_file)] if os.path.exists(ignore_file) else []
    hits = scan(diff_for(command, cwd), [i for i in ignored if i and not i.startswith("#")])
    if not hits:
        return 0
    listing = "; ".join(f"{p}:{n} {k} ({v})" for p, n, k, v in hits[:10])
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"ai-safety-gate: refusing to commit/push secrets - {listing}. "
                                    "Move them to environment variables or a secret manager, unstage them, and rotate any real credential. "
                                    "False positive? Add the path to .gitleaksignore.",
    }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

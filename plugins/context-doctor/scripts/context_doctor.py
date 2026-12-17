#!/usr/bin/env python3
"""context-doctor: audit a repo's Claude Code context - CLAUDE.md files, skills, agents, commands
and hooks - for bloat, conflicts, stale references and broken config.

    context_doctor.py [REPO] [--json] [--max-tokens 2500] [--fail-on high|medium|low|never]

Exit code is 1 when a finding at or above --fail-on (default: high) exists, so it can run in CI.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

SEVERITY = {"high": 3, "medium": 2, "low": 1, "info": 0}
PENALTY = {"high": 15, "medium": 6, "low": 2, "info": 0}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "target", ".terraform", "vendor"}
HOOK_EVENTS = {"PreToolUse", "PostToolUse", "PostToolUseFailure", "UserPromptSubmit", "Notification", "Stop",
               "SubagentStart", "SubagentStop", "PreCompact", "PostCompact", "SessionStart", "SessionEnd",
               "PermissionRequest", "PermissionDenied", "Setup", "TeammateIdle", "TaskCreated", "TaskCompleted",
               "Elicitation", "ElicitationResult", "ConfigChange", "InstructionsLoaded", "WorktreeCreate",
               "WorktreeRemove", "CwdChanged", "FileChanged", "StopFailure", "UserPromptExpansion"}
PATH_EXTS = (".md", ".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".yaml", ".yml", ".toml", ".sh", ".go", ".rs",
             ".sql", ".tf", ".css", ".html", ".txt", ".env", ".ps1", ".cfg", ".ini", ".lock", ".mjs", ".cjs")
SECRET_RES = [
    ("Anthropic/OpenAI key", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]
LOCKFILES = {"npm": "package-lock.json", "pnpm": "pnpm-lock.yaml", "yarn": "yarn.lock", "bun": "bun.lockb"}
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass
class Finding:
    id: str
    severity: str
    file: str
    line: int | None
    message: str
    fix: str


def tokens(text: str) -> int:
    return max(1, round(len(text) / 4))


def walk(root: Path, name_pred) -> list[Path]:
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not (d.startswith(".") and d not in (".claude", ".claude-plugin", ".github"))]
        out += [Path(dirpath) / f for f in filenames if name_pred(Path(dirpath) / f)]
    return sorted(out)


def frontmatter(text: str) -> tuple[dict | None, str]:
    """Parse simple `key: value` YAML frontmatter. Returns (None, text) when there is none."""
    if not text.startswith("---"):
        return None, text
    end = text.find("\n---", 3)
    if end == -1:
        return None, text
    meta, key = {}, None
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            meta[key] = m.group(2).strip().strip("\"'")
        elif key and line.startswith((" ", "\t")):  # folded continuation
            meta[key] = (meta[key] + " " + line.strip()).strip()
    return meta, text[end + 4:]


class Doctor:
    def __init__(self, root: Path, max_tokens: int = 2500):
        self.root = root.resolve()
        self.max_tokens = max_tokens
        self.findings: list[Finding] = []
        self.stats: dict = {}

    def rel(self, p: Path) -> str:
        try:
            return str(p.resolve().relative_to(self.root))
        except ValueError:
            return str(p)

    def add(self, id_, sev, path, line, msg, fix):
        self.findings.append(Finding(id_, sev, self.rel(path) if isinstance(path, Path) else path, line, msg, fix))

    # ------------------------------------------------------------ CLAUDE.md
    def memory_files(self) -> list[Path]:
        names = {"CLAUDE.md", "CLAUDE.local.md", "AGENTS.md"}
        return walk(self.root, lambda p: p.name in names)

    def check_memory(self):
        files = self.memory_files()
        self.stats["memory_files"] = len(files)
        seen_lines: dict[str, list[tuple[Path, int]]] = defaultdict(list)
        always, never = defaultdict(list), defaultdict(list)
        pm_claims: list[tuple[str, Path, int]] = []
        total = 0
        for f in files:
            text = f.read_text(encoding="utf-8", errors="replace")
            t = tokens(text)
            total += t if f.parent == self.root or f.parent == self.root / ".claude" else 0
            if t > self.max_tokens * 2.4:
                self.add("CD001", "high", f, None, f"{t:,} tokens: loaded into every session, crowding out real context",
                         "Move reference material into skills or docs and @-import only what every session needs; keep this file to rules and commands.")
            elif t > self.max_tokens:
                self.add("CD001", "medium", f, None, f"{t:,} tokens (budget {self.max_tokens:,})",
                         "Trim: drop anything Claude can read from the code itself, and move long how-tos into skills.")
            in_code = False
            for n, line in enumerate(text.splitlines(), 1):
                if line.strip().startswith("```"):
                    in_code = not in_code
                    continue
                norm = re.sub(r"\s+", " ", re.sub(r"^[\s>*+\-\d.)#]+", "", line)).strip().lower().rstrip(".")
                if len(norm) >= 25 and not in_code:
                    seen_lines[norm].append((f, n))
                if not in_code:
                    self._rules(line, f, n, always, never, pm_claims)
                    self._secrets(line, f, n)
                self._refs(line, f, n, in_code)
        self.stats["memory_tokens_root"] = total
        for norm, locs in seen_lines.items():
            if len(locs) > 1:
                f, n = locs[1]
                where = ", ".join(f"{self.rel(p)}:{ln}" for p, ln in locs)
                self.add("CD002", "low", f, n, f"duplicate rule appears {len(locs)} times ({where}): \"{norm[:70]}\"",
                         "Keep it once, in the most general CLAUDE.md that applies.")
        for phrase, locs in always.items():
            if phrase in never:
                (fa, na), (fn, nn) = locs[0], never[phrase][0]
                self.add("CD003", "high", fa, na,
                         f"conflicting rules: 'always {phrase}' ({self.rel(fa)}:{na}) vs 'never {phrase}' ({self.rel(fn)}:{nn})",
                         "Decide which is true and delete the other; if both apply in different places, say where.")
        self._package_managers(pm_claims)

    def _rules(self, line, f, n, always, never, pm_claims):
        low = line.lower()
        for m in re.finditer(r"\balways\s+([a-z][a-z0-9 _\-/.`']{3,40})", low):
            always[self._phrase(m.group(1))].append((f, n))
        for m in re.finditer(r"\b(?:never|don't|do not|avoid)\s+([a-z][a-z0-9 _\-/.`']{3,40})", low):
            never[self._phrase(m.group(1))].append((f, n))
        for m in re.finditer(r"\b(?:use|using|run with|prefer)\s+`?(npm|pnpm|yarn|bun)\b", low):
            if not re.search(r"\b(?:never|don't|do not|not)\s+(?:use\s+)?`?" + m.group(1), low):
                pm_claims.append((m.group(1), f, n))

    @staticmethod
    def _phrase(s: str) -> str:
        words = re.sub(r"[`'.,;:]", "", s).split()
        return " ".join(words[:4])

    def _package_managers(self, claims):
        present = {pm for pm, lock in LOCKFILES.items() if (self.root / lock).exists()}
        named = defaultdict(list)
        for pm, f, n in claims:
            named[pm].append((f, n))
        if len(named) > 1:
            locs = "; ".join(f"{pm} at {self.rel(v[0][0])}:{v[0][1]}" for pm, v in named.items())
            f, n = next(iter(named.values()))[0]
            self.add("CD003", "medium", f, n, f"CLAUDE.md files name different package managers ({locs})",
                     "Say one package manager, matching the lockfile.")
        for pm, locs in named.items():
            if present and pm not in present:
                f, n = locs[0]
                self.add("CD004", "high", f, n, f"says to use {pm}, but the repo has {', '.join(LOCKFILES[p] for p in sorted(present))}",
                         f"Update the instruction to {'/'.join(sorted(present))}, or remove it.")

    def _secrets(self, line, f, n):
        for kind, rx in SECRET_RES:
            if rx.search(line):
                self.add("CD012", "high", f, n, f"looks like a {kind} in a context file Claude reads every session",
                         "Remove it, rotate it, and reference an environment variable instead.")

    def _refs(self, line, f, n, in_code):
        # @imports
        for m in re.finditer(r"(?:^|\s)@([~\w./-]+\w)", line):
            target = m.group(1)
            if "/" in target or target.endswith(PATH_EXTS):
                p = Path(os.path.expanduser(target)) if target.startswith("~") else (f.parent / target)
                if not p.exists() and not target.startswith("~"):
                    self.add("CD011", "high", f, n, f"@import of '{target}' doesn't exist", "Fix the path or remove the import.")
        if in_code:
            return
        for m in re.finditer(r"`([^`\s]+)`", line):
            tok = m.group(1).rstrip(".,:;)")
            self._path_ref(tok, f, n)
        for m in re.finditer(r"\b(npm run|pnpm(?: run)?|yarn(?: run)?|bun run)\s+([a-z0-9:_-]+)", line):
            self._script_ref(m.group(2), f, n, m.group(0))
        for m in re.finditer(r"\bmake\s+([a-z0-9][a-z0-9_-]*)\b", line):
            self._make_ref(m.group(1), f, n)

    def _path_ref(self, tok, f, n):
        if (tok.startswith(("http", "$", "~", "<", "-", "@", "*", "/")) or "*" in tok or "{" in tok or "<" in tok
                or "=" in tok or "(" in tok or tok.count("/") == 0 and not tok.endswith(PATH_EXTS)):
            return
        if not (("/" in tok and re.fullmatch(r"[\w./-]+", tok)) or tok.endswith(PATH_EXTS)):
            return
        if tok.endswith(PATH_EXTS) and "/" not in tok and not (f.parent / tok).exists() and not (self.root / tok).exists():
            # bare filenames are often examples ("create a `config.yaml`"); only flag if referenced as "see/in/edit"
            return
        if (f.parent / tok).exists() or (self.root / tok).exists():
            return
        self.add("CD004", "medium", f, n, f"refers to `{tok}`, which doesn't exist",
                 "Update the path (it may have moved) or delete the line.")

    def _scripts(self) -> set[str] | None:
        pj = self.root / "package.json"
        if not pj.exists():
            return None
        try:
            return set((json.loads(pj.read_text()).get("scripts") or {}).keys())
        except json.JSONDecodeError:
            return None

    def _script_ref(self, name, f, n, full):
        builtin = {"install", "add", "remove", "test", "start", "ci", "dlx", "exec", "run", "init", "create", "i", "x", "why", "audit", "outdated", "update", "upgrade", "link", "publish", "pack", "version"}
        scripts = self._scripts()
        if scripts is None or name in scripts or (name in builtin and not full.endswith(" run " + name)):
            return
        self.add("CD005", "high", f, n, f"`{full}` but package.json has no '{name}' script ({', '.join(sorted(scripts)) or 'no scripts'})",
                 "Point it at a script that exists, or add the script.")

    def _make_ref(self, target, f, n):
        mk = self.root / "Makefile"
        if not mk.exists():
            return
        targets = set(re.findall(r"^([A-Za-z0-9][\w.-]*)\s*:(?!=)", mk.read_text(errors="replace"), re.M))
        if target not in targets:
            self.add("CD005", "high", f, n, f"`make {target}` but the Makefile has no '{target}' target",
                     "Point it at a target that exists, or add it.")

    # ------------------------------------------------------------ skills, agents, commands
    def check_skills(self):
        skills = walk(self.root, lambda p: p.name == "SKILL.md")
        self.stats["skills"] = len(skills)
        names = defaultdict(list)
        for s in skills:
            meta, body = frontmatter(s.read_text(encoding="utf-8", errors="replace"))
            if meta is None:
                self.add("CD006", "high", s, 1, "no frontmatter, so Claude can't discover this skill",
                         "Start the file with ---, name: <folder-name>, description: <what + when>, ---")
                continue
            name, desc = meta.get("name", ""), meta.get("description", "")
            if not name:
                self.add("CD006", "high", s, 1, "frontmatter has no name", f"Add name: {s.parent.name}")
            else:
                names[name].append(s)
                if not NAME_RE.fullmatch(name) or len(name) > 64:
                    self.add("CD006", "medium", s, 1, f"name '{name}' should be lowercase letters, digits and hyphens (max 64)",
                             "Rename it, e.g. " + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"))
                if name != s.parent.name:
                    self.add("CD006", "low", s, 1, f"name '{name}' differs from its folder '{s.parent.name}'",
                             "Make them match so the skill is easy to find and invoke.")
            if not desc:
                self.add("CD006", "high", s, 1, "frontmatter has no description, so the skill will never trigger",
                         "Describe what it does and when to use it, with the words users actually say.")
            else:
                if len(desc) > 1024:
                    self.add("CD006", "medium", s, 1, f"description is {len(desc)} characters (limit 1024)", "Cut it to the trigger conditions.")
                if len(desc) < 60:
                    self.add("CD006", "medium", s, 1, f"description is only {len(desc)} characters: too vague to trigger reliably",
                             "Say what it does AND when to use it (file types, phrases, tasks).")
                elif not re.search(r"\b(use|when|whenever|if|for)\b", desc, re.I):
                    self.add("CD006", "low", s, 1, "description says what the skill is but not when to use it",
                             "Add 'Use when ...' with the situations and phrases that should trigger it.")
            t = tokens(body)
            if t > 5000:
                self.add("CD006", "low", s, None, f"SKILL.md body is {t:,} tokens", "Move detail into reference files the skill links to.")
            for m in re.finditer(r"\]\((?!https?:|#|mailto:)([^)\s]+)\)", body):
                target = m.group(1).split("#")[0]
                if target and not (s.parent / target).exists():
                    self.add("CD004", "medium", s, None, f"links to '{target}', which isn't in the skill folder", "Fix the link or add the file.")
            for m in re.finditer(r"(?:\$\{CLAUDE_PLUGIN_ROOT\}|\$CLAUDE_PLUGIN_ROOT)/([\w./-]+)", body):
                plugin_root = next((p for p in s.parents if (p / ".claude-plugin/plugin.json").exists()), None)
                if plugin_root and not (plugin_root / m.group(1)).exists():
                    self.add("CD004", "high", s, None, f"runs ${{CLAUDE_PLUGIN_ROOT}}/{m.group(1)}, which doesn't exist", "Fix the path.")
        for name, paths in names.items():
            if len(paths) > 1:
                self.add("CD007", "medium", paths[1], 1, f"skill name '{name}' is used by {len(paths)} skills: "
                         + ", ".join(self.rel(p) for p in paths), "Give each skill a unique name.")

    def check_agents_and_commands(self):
        agents = [p for p in walk(self.root, lambda p: p.suffix == ".md" and p.parent.name == "agents")]
        commands = [p for p in walk(self.root, lambda p: p.suffix == ".md" and "commands" in p.parts)]
        self.stats["agents"], self.stats["commands"] = len(agents), len(commands)
        seen = defaultdict(list)
        for a in agents:
            meta, _ = frontmatter(a.read_text(encoding="utf-8", errors="replace"))
            if meta is None or not meta.get("description"):
                self.add("CD008", "high", a, 1, "subagent has no description, so Claude never knows when to delegate to it",
                         "Add frontmatter with name and a description of when to use it.")
                continue
            name = meta.get("name") or a.stem
            seen[name].append(a)
            if len(meta["description"]) < 40:
                self.add("CD008", "medium", a, 1, "subagent description is too short to route work to it reliably",
                         "Say what it's for and when to use it ('Use when ...').")
            tools = meta.get("tools", "")
            if tools and re.search(r"\bBash\b(?!\()", tools) and re.search(r"review|audit|read-only|readonly", meta["description"], re.I):
                self.add("CD008", "low", a, 1, "a review/audit agent has unrestricted Bash",
                         "Scope it, e.g. Bash(git diff:*), or drop it.")
        for name, paths in seen.items():
            if len(paths) > 1:
                self.add("CD007", "medium", paths[1], 1, f"subagent name '{name}' is defined {len(paths)} times", "Rename one.")
        for c in commands:
            meta, _ = frontmatter(c.read_text(encoding="utf-8", errors="replace"))
            if not meta or not meta.get("description"):
                self.add("CD009", "low", c, 1, "slash command has no description, so /help shows nothing useful",
                         "Add frontmatter: description: <one line>")

    # ------------------------------------------------------------ hooks and settings
    def check_hooks(self):
        files = [p for p in (self.root / ".claude/settings.json", self.root / ".claude/settings.local.json") if p.exists()]
        files += walk(self.root, lambda p: p.name == "hooks.json" and p.parent.name == "hooks")
        self.stats["hook_files"] = len(files)
        for f in files:
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                self.add("CD010", "high", f, e.lineno, f"invalid JSON: {e.msg}. Claude Code ignores the whole file",
                         "Fix the JSON (trailing commas and comments aren't allowed).")
                continue
            hooks = data.get("hooks") or {}
            if not isinstance(hooks, dict):
                self.add("CD010", "high", f, None, "'hooks' must be an object keyed by event name", "See the hooks docs.")
                continue
            plugin_root = next((p for p in f.parents if (p / ".claude-plugin/plugin.json").exists()), None)
            for event, groups in hooks.items():
                if event not in HOOK_EVENTS:
                    self.add("CD010", "high", f, None, f"unknown hook event '{event}', so it never fires",
                             "Check the spelling against the hook event list (e.g. PreToolUse, PostToolUse, Stop).")
                for g in groups or []:
                    for h in (g or {}).get("hooks", []):
                        if h.get("type") == "command":
                            self._hook_command(h.get("command", ""), f, plugin_root)

    def _hook_command(self, cmd: str, f: Path, plugin_root: Path | None):
        expanded = cmd.replace("${CLAUDE_PROJECT_DIR}", str(self.root)).replace("$CLAUDE_PROJECT_DIR", str(self.root))
        if plugin_root:
            expanded = expanded.replace("${CLAUDE_PLUGIN_ROOT}", str(plugin_root)).replace("$CLAUDE_PLUGIN_ROOT", str(plugin_root))
        for tok in re.findall(r"[\"']?([\w${}~./-]+\.(?:py|sh|js|mjs|ts|rb|ps1))[\"']?", expanded.replace('"', "").replace("'", "")):
            if "$" in tok:
                continue
            p = Path(os.path.expanduser(tok))
            if not p.is_absolute():
                p = self.root / p
            if not p.exists():
                self.add("CD010", "high", f, None, f"hook runs '{tok}', which doesn't exist, so it fails on every event",
                         "Fix the path; use \"$CLAUDE_PROJECT_DIR\" (or ${CLAUDE_PLUGIN_ROOT} in plugins) so it works from any directory.")
            elif p.suffix == ".sh" and not os.access(p, os.X_OK) and not re.search(r"\b(bash|sh|zsh)\s", expanded):
                self.add("CD010", "medium", f, None, f"hook script '{tok}' isn't executable", f"chmod +x {self.rel(p)}")
        if re.search(r"(?:^|\s)(?:\./|scripts/|\.claude/)", cmd) and "CLAUDE_PROJECT_DIR" not in cmd and "CLAUDE_PLUGIN_ROOT" not in cmd:
            self.add("CD010", "low", f, None, f"hook command uses a relative path ('{cmd[:60]}')",
                     "Prefix it with \"$CLAUDE_PROJECT_DIR\"/ so it works when Claude's working directory changes.")

    # ------------------------------------------------------------ run
    def run(self) -> dict:
        self.check_memory()
        self.check_skills()
        self.check_agents_and_commands()
        self.check_hooks()
        self.findings.sort(key=lambda x: (-SEVERITY[x.severity], x.file, x.line or 0))
        score = max(0, 100 - sum(PENALTY[f.severity] for f in self.findings))
        return {"root": str(self.root), "score": score, "stats": self.stats, "findings": [asdict(f) for f in self.findings]}


def render(report: dict) -> str:
    s = report["stats"]
    grade = "healthy" if report["score"] >= 85 else "needs attention" if report["score"] >= 60 else "unhealthy"
    out = [f"# Context health: {report['score']}/100 ({grade})", "",
           f"{s.get('memory_files', 0)} CLAUDE.md/AGENTS.md files (~{s.get('memory_tokens_root', 0):,} tokens loaded at the root), "
           f"{s.get('skills', 0)} skills, {s.get('agents', 0)} agents, {s.get('commands', 0)} commands, {s.get('hook_files', 0)} hook files.", ""]
    if not report["findings"]:
        out.append("No problems found.")
    for sev in ("high", "medium", "low"):
        items = [f for f in report["findings"] if f["severity"] == sev]
        if items:
            out.append(f"## {sev.title()} ({len(items)})")
            for f in items:
                loc = f["file"] + (f":{f['line']}" if f["line"] else "")
                out.append(f"- **{f['id']}** `{loc}`: {f['message']}  \n  Fix: {f['fix']}")
            out.append("")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Audit Claude Code context files")
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--max-tokens", type=int, default=2500, help="token budget per CLAUDE.md (default 2500)")
    ap.add_argument("--fail-on", choices=["high", "medium", "low", "never"], default="high")
    a = ap.parse_args(argv)
    root = Path(a.repo)
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    report = Doctor(root, a.max_tokens).run()
    print(json.dumps(report, indent=2) if a.json else render(report))
    if a.fail_on == "never":
        return 0
    return 1 if any(SEVERITY[f["severity"]] >= SEVERITY[a.fail_on] for f in report["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())

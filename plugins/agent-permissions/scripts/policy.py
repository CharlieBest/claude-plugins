#!/usr/bin/env python3
"""agent-permissions: a policy engine for Claude Code tool calls.

Runs as a PreToolUse hook (JSON event on stdin) and as a CLI:

    policy.py hook                                   # what hooks.json runs
    policy.py check --tool Bash --input '{"command": "git push"}' [--agent reviewer]
    policy.py validate [--policy PATH]
    policy.py init [--policy PATH]                   # write the starter policy

A policy (.claude/agent-policy.yaml) gives allow / ask / deny rules per agent for five categories:
bash commands, files read, files written, network hosts and MCP tools, plus whole tool names.
Precedence for one check is deny > ask > allow; across all checks for a call the strictest wins.
A call is only auto-allowed when every check is explicitly allowed; anything unmatched falls back
to the category or policy default, and "pass" hands it to Claude Code's normal permission rules.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import shlex
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from miniyaml import YAMLError, load_yaml  # noqa: E402

DECISIONS = ("allow", "ask", "deny", "pass")
RANK = {"pass": 0, "allow": 1, "ask": 2, "deny": 3}
CATEGORIES = ("bash", "read", "write", "network", "mcp", "tools")
POLICY_NAMES = (".claude/agent-policy.yaml", ".claude/agent-policy.yml", ".claude/agent-policy.json")
TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "agent-policy.yaml"

READ_CMDS = {"cat", "less", "more", "head", "tail", "bat", "source", ".", "strings", "xxd", "od", "base64", "nl"}
WRITE_CMDS = {"rm", "shred", "truncate", "touch", "chmod", "chown"}
WRAPPERS = {"sudo", "env", "nohup", "time", "command", "exec", "nice", "doas"}
URL_RE = re.compile(r"\b(?:https?|ftp|wss?)://([^/\s\"':?#]+)", re.I)
NET_CMDS = {"curl", "wget", "nc", "ncat", "ssh", "scp", "sftp", "rsync", "telnet", "ftp"}


class PolicyError(ValueError):
    pass


@dataclass
class Check:
    category: str
    subject: str
    decision: str = "pass"
    rule: str = ""


@dataclass
class Result:
    decision: str
    agent: str
    checks: list[Check] = field(default_factory=list)
    reason: str = ""


# ---------------------------------------------------------------- policy loading
def find_policy(cwd: str, explicit: str | None = None) -> Path | None:
    if explicit:
        p = Path(os.path.expanduser(explicit))
        if not p.is_absolute():
            p = Path(cwd) / p
        return p if p.exists() else None
    for name in POLICY_NAMES:
        p = Path(cwd) / name
        if p.exists():
            return p
    home = Path(os.path.expanduser("~/.claude/agent-policy.yaml"))
    return home if home.exists() else None


def load_policy(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    try:
        data = json.loads(text) if path.suffix == ".json" else load_yaml(text)
    except (YAMLError, json.JSONDecodeError) as e:
        raise PolicyError(f"{path.name}: {e}") from e
    return validate(data)


def _patterns(value, where: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, (str, int)) for v in value):
        return [str(v) for v in value]
    raise PolicyError(f"{where} must be a list of patterns")


def validate(data) -> dict:
    if not isinstance(data, dict):
        raise PolicyError("policy must be a mapping")
    unknown = set(data) - {"version", "default", "agents", "audit_log"}
    if unknown:
        raise PolicyError(f"unknown top-level keys: {', '.join(sorted(unknown))}")
    if data.get("version", 1) != 1:
        raise PolicyError("only version: 1 is supported")
    default = data.get("default", "pass")
    if default not in DECISIONS:
        raise PolicyError(f"default must be one of {', '.join(DECISIONS)}")
    agents = data.get("agents") or {}
    if not isinstance(agents, dict):
        raise PolicyError("agents must be a mapping of agent name to rules")
    clean: dict = {}
    for agent, cats in agents.items():
        cats = cats or {}
        if not isinstance(cats, dict):
            raise PolicyError(f"agents.{agent} must be a mapping")
        clean[str(agent)] = {}
        for cat, rules in cats.items():
            if cat not in CATEGORIES:
                raise PolicyError(f"agents.{agent}: unknown category {cat!r} (use {', '.join(CATEGORIES)})")
            rules = rules or {}
            if not isinstance(rules, dict):
                raise PolicyError(f"agents.{agent}.{cat} must be a mapping with allow/ask/deny/default")
            bad = set(rules) - {"allow", "ask", "deny", "default"}
            if bad:
                raise PolicyError(f"agents.{agent}.{cat}: unknown keys {', '.join(sorted(bad))}")
            if "default" in rules and rules["default"] not in DECISIONS:
                raise PolicyError(f"agents.{agent}.{cat}.default must be one of {', '.join(DECISIONS)}")
            clean[str(agent)][cat] = {
                d: _patterns(rules.get(d), f"agents.{agent}.{cat}.{d}") for d in ("allow", "ask", "deny")
            }
            if "default" in rules:
                clean[str(agent)][cat]["default"] = rules["default"]
    return {"default": default, "agents": clean, "audit_log": data.get("audit_log")}


def rules_for(policy: dict, agent: str) -> dict:
    """Merge the '*' rules with the agent's own. Lists add up; the agent's default wins."""
    merged: dict = {}
    for name in ("*", agent):
        for cat, rules in policy["agents"].get(name, {}).items():
            m = merged.setdefault(cat, {"allow": [], "ask": [], "deny": []})
            for d in ("allow", "ask", "deny"):
                m[d] = m[d] + rules[d]
            if "default" in rules:
                m["default"] = rules["default"]
    return merged


# ---------------------------------------------------------------- matching
def glob_to_regex(pattern: str) -> re.Pattern:
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def match_path(pattern: str, path: str, cwd: str) -> bool:
    """Absolute or ~ patterns match the full path. Relative patterns with a / match from the project
    root; bare names like .env or *.pem match the file name anywhere (gitignore style)."""
    pattern = os.path.expanduser(pattern)
    if pattern.startswith("/"):
        p = pattern.rstrip("/")
        if glob_to_regex(p).match(path):
            return True
        return "*" not in p and path.startswith(p + "/")  # a directory covers everything under it
    root = os.path.realpath(cwd)
    rel = os.path.relpath(path, root) if (path == root or path.startswith(root + os.sep)) else None
    if "/" not in pattern.rstrip("/"):
        name_rx = glob_to_regex(pattern.rstrip("/"))
        return any(name_rx.match(part) for part in path.split("/") if part)
    if rel is None:
        return False
    p = pattern.rstrip("/")
    return bool(glob_to_regex(p).match(rel)) or rel.startswith(p + "/")


def match(category: str, pattern: str, subject: str, cwd: str) -> bool:
    if category in ("read", "write"):
        return match_path(pattern, subject, cwd)
    if category == "network":
        pattern = pattern.lower()
        return fnmatch.fnmatchcase(subject, pattern) or (pattern.startswith("*.") and subject == pattern[2:])
    return fnmatch.fnmatchcase(subject, pattern)


def decide(check: Check, rules: dict, policy_default: str, cwd: str) -> Check:
    cat = rules.get(check.category)
    if cat:
        for d in ("deny", "ask", "allow"):
            for pat in cat[d]:
                if match(check.category, pat, check.subject, cwd):
                    check.decision, check.rule = d, f"{check.category}.{d}: {pat}"
                    return check
        if "default" in cat:
            check.decision, check.rule = cat["default"], f"{check.category}.default"
            return check
    check.decision, check.rule = policy_default, "default"
    return check


# ---------------------------------------------------------------- turning tool calls into checks
def split_commands(command: str) -> list[str]:
    """Split a shell command line into simple commands on ; && || | & and newlines, outside quotes.
    Contents of $(...) and backticks are returned as separate commands too."""
    parts, buf, quote, i = [], [], None, 0
    subs: list[str] = []
    while i < len(command):
        ch = command[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(command):
                buf.append(command[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            elif quote == '"' and command.startswith("$(", i):
                end = _matching_paren(command, i + 1)
                subs.append(command[i + 2:end])
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            buf.append(ch)
        elif command.startswith("$(", i):
            end = _matching_paren(command, i + 1)
            subs.append(command[i + 2:end])
            buf.append(command[i:end + 1])
            i = end
        elif ch == "`":
            end = command.find("`", i + 1)
            end = len(command) if end == -1 else end
            subs.append(command[i + 1:end])
            buf.append(command[i:end + 1])
            i = end
        elif ch in ";\n|&":
            if ch == "&" and i + 1 < len(command) and command[i + 1] == ">":  # &> redirect
                buf.append(ch)
            elif ch == "&" and buf and buf[-1] in "<>":  # 2>&1
                buf.append(ch)
            else:
                parts.append("".join(buf))
                buf = []
                if command.startswith(("&&", "||"), i):
                    i += 1
        else:
            buf.append(ch)
        i += 1
    parts.append("".join(buf))
    out = [" ".join(p.split()) for p in parts if p.strip()]
    for s in subs:
        out.extend(split_commands(s))
    return out


def _matching_paren(s: str, open_idx: int) -> int:
    depth = 0
    for j in range(open_idx, len(s)):
        if s[j] == "(":
            depth += 1
        elif s[j] == ")":
            depth -= 1
            if depth == 0:
                return j
    return len(s)


def _words(cmd: str) -> list[str]:
    try:
        return shlex.split(cmd)
    except ValueError:
        return cmd.split()


def strip_wrappers(words: list[str]) -> list[str]:
    """Drop leading VAR=value assignments and wrappers like sudo/env/nohup, so 'sudo rm' is seen as 'rm'."""
    w = list(words)
    while w:
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", w[0]):
            w.pop(0)
        elif w[0] in WRAPPERS:
            w.pop(0)
            while w and w[0].startswith("-"):  # sudo -u root, env -i
                flag = w.pop(0)
                if flag in ("-u", "-g", "-n") and w:
                    w.pop(0)
        else:
            break
    return w


def resolve_path(p: str, cwd: str) -> str:
    p = os.path.expanduser(os.path.expandvars(p))
    if not os.path.isabs(p):
        p = os.path.join(cwd, p)
    return os.path.realpath(p)


def bash_checks(command: str, cwd: str, depth: int = 0) -> list[Check]:
    checks: list[Check] = []
    full = " ".join(command.split())
    checks.append(Check("bash", full))
    for seg in split_commands(command):
        words = _words(seg)
        core = strip_wrappers(words)
        normalised = " ".join(core)
        if seg != full:
            checks.append(Check("bash", seg))
        if normalised and normalised != seg:
            checks.append(Check("bash", normalised))
        if not core:
            continue
        prog = os.path.basename(core[0])
        # bash -c "...", sh -c, eval "..." - check what actually runs
        if depth < 3 and ((prog in ("bash", "sh", "zsh", "dash") and "-c" in core) or prog == "eval"):
            idx = core.index("-c") + 1 if "-c" in core else 1
            if idx < len(core):
                checks.extend(bash_checks(" ".join(core[idx:]), cwd, depth + 1))
        args = [a for a in core[1:] if not a.startswith("-")]
        if prog in READ_CMDS:
            checks += [Check("read", resolve_path(a, cwd)) for a in args]
        if prog in ("grep", "rg", "egrep") and len(args) > 1:
            checks += [Check("read", resolve_path(a, cwd)) for a in args[1:]]
        if prog in ("cp", "scp", "rsync") and args:
            checks += [Check("read", resolve_path(a, cwd)) for a in args[:-1] if ":" not in a]
        if prog in WRITE_CMDS:
            checks += [Check("write", resolve_path(a, cwd)) for a in args if not re.fullmatch(r"[0-7]{3,4}|[ugoa]*[+-=][rwx]+", a)]
        if prog in ("cp", "mv", "tee", "install", "ln") and args:
            targets = args if prog == "tee" else args[-1:]
            checks += [Check("write", resolve_path(a, cwd)) for a in targets]
        if prog == "mv" and len(args) > 1:
            checks += [Check("write", resolve_path(a, cwd)) for a in args[:-1]]
        for m in re.finditer(r"(?<![0-9&])>>?\s*([^\s;|&<>]+)|[0-9]>>?\s*([^\s&;|<>][^\s;|<>]*)", seg):
            target = m.group(1) or m.group(2)
            if target and target not in ("/dev/null", "/dev/stdout", "/dev/stderr") and not target.startswith("&"):
                checks.append(Check("write", resolve_path(target.strip("\"'"), cwd)))
        for m in re.finditer(r"<\s*([^\s;|&<>(]+)", seg):
            checks.append(Check("read", resolve_path(m.group(1).strip("\"'"), cwd)))
        hosts = {m.group(1).lower().split("@")[-1] for m in URL_RE.finditer(seg)}
        if prog in NET_CMDS:
            for a in args:
                h = a.split("@")[-1].split(":")[0] if ("@" in a or prog in ("ssh", "nc", "ncat", "telnet")) else ""
                if h and re.fullmatch(r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}|\d+\.\d+\.\d+\.\d+", h):
                    hosts.add(h.lower())
        checks += [Check("network", h) for h in sorted(hosts)]
    return checks


def tool_checks(tool: str, tool_input: dict, cwd: str) -> list[Check]:
    checks = [Check("tools", tool)]
    ti = tool_input or {}
    if tool == "Bash":
        checks += bash_checks(str(ti.get("command", "")), cwd)
    elif tool in ("Read", "NotebookRead"):
        if ti.get("file_path") or ti.get("notebook_path"):
            checks.append(Check("read", resolve_path(ti.get("file_path") or ti.get("notebook_path"), cwd)))
    elif tool in ("Grep", "Glob", "LS"):
        checks.append(Check("read", resolve_path(ti.get("path") or cwd, cwd)))
    elif tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        p = ti.get("file_path") or ti.get("notebook_path")
        if p:
            checks.append(Check("write", resolve_path(p, cwd)))
    elif tool == "WebFetch":
        m = URL_RE.search(str(ti.get("url", "")))
        if m:
            checks.append(Check("network", m.group(1).lower().split("@")[-1]))
    elif tool.startswith("mcp__"):
        checks.append(Check("mcp", tool))
    return checks


def evaluate(policy: dict, tool: str, tool_input: dict, agent: str, cwd: str) -> Result:
    rules = rules_for(policy, agent)
    checks = [decide(c, rules, policy["default"], cwd) for c in tool_checks(tool, tool_input, cwd)]
    # Count a check if a rule matched it, or if its category is configured (an unlisted file in a
    # configured category stops auto-allow). Unconfigured categories and an unmatched tool name don't count.
    considered = [c for c in checks if c.rule != "default" or (c.category in rules and c.category != "tools")]
    if not considered:
        return Result(policy["default"], agent, checks,
                      f"agent-permissions policy default ({policy['default']}) for {tool}" if policy["default"] in ("ask", "deny") else "")
    worst = max(considered, key=lambda c: RANK[c.decision])
    if worst.decision in ("deny", "ask"):
        decision = worst.decision
    elif all(c.decision == "allow" for c in considered):
        decision = "allow"
    else:
        decision = "pass"
    hits = [c for c in considered if c.decision == decision and c.rule]
    reason = ""
    if decision in ("deny", "ask"):
        who = "" if agent == "main" else f" for agent '{agent}'"
        detail = "; ".join(f"{c.category} '{_short(c.subject)}' matched {c.rule}" for c in hits[:3])
        verb = "blocked" if decision == "deny" else "needs your approval"
        reason = f"agent-permissions policy {verb}{who}: {detail}"
    return Result(decision, agent, checks, reason)


def _short(s: str, n: int = 80) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------- audit + entry points
def audit(policy: dict, cwd: str, event: dict, result: Result) -> None:
    log = policy.get("audit_log")
    if not log:
        return
    path = Path(os.path.expanduser(log))
    if not path.is_absolute():
        path = Path(cwd) / path
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "session": event.get("session_id"),
        "agent": result.agent,
        "tool": event.get("tool_name"),
        "decision": result.decision,
        "rules": sorted({c.rule for c in result.checks if c.rule and c.rule != "default"}),
        "subject": _short(next((c.subject for c in result.checks if c.category != "tools"), ""), 200),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except OSError:
        pass  # never break the session because the log can't be written


def agent_of(event: dict) -> str:
    return str(event.get("agent_type") or event.get("subagent_type") or "main")


def hook_main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0  # never break the session on bad input
    cwd = event.get("cwd") or os.getcwd()
    path = find_policy(cwd, os.environ.get("CLAUDE_PLUGIN_OPTION_POLICY_PATH") or None)
    if not path:
        return 0
    try:
        policy = load_policy(path)
    except PolicyError as e:
        # fail closed but recoverable: a broken policy shouldn't silently allow everything
        _emit("ask", f"agent-permissions: the policy file is invalid ({e}). Fix it with /policy-check, or approve this call manually.")
        return 0
    result = evaluate(policy, str(event.get("tool_name", "")), event.get("tool_input") or {}, agent_of(event), cwd)
    audit(policy, cwd, event, result)
    if result.decision == "pass":
        return 0
    _emit(result.decision, result.reason or "agent-permissions policy allowed this call")
    return 0


def _emit(decision: str, reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": decision, "permissionDecisionReason": reason}}))


def cli(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("hook")
    c = sub.add_parser("check", help="dry-run one tool call against the policy")
    c.add_argument("--tool", required=True)
    c.add_argument("--input", default="{}", help="tool_input as JSON, e.g. '{\"command\": \"git push\"}'")
    c.add_argument("--agent", default="main")
    c.add_argument("--policy")
    c.add_argument("--cwd", default=os.getcwd())
    c.add_argument("--json", action="store_true")
    v = sub.add_parser("validate")
    v.add_argument("--policy")
    v.add_argument("--cwd", default=os.getcwd())
    i = sub.add_parser("init")
    i.add_argument("--policy", default=POLICY_NAMES[0])
    i.add_argument("--cwd", default=os.getcwd())
    a = ap.parse_args(argv)

    if a.cmd == "hook":
        return hook_main()
    if a.cmd == "init":
        dest = Path(a.cwd) / a.policy
        if dest.exists():
            print(f"{dest} already exists; not overwriting it.", file=sys.stderr)
            return 1
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"wrote {dest}")
        return 0
    path = find_policy(a.cwd, a.policy)
    if not path:
        print("no policy found (looked for " + ", ".join(POLICY_NAMES) + " and ~/.claude/agent-policy.yaml)", file=sys.stderr)
        return 2
    try:
        policy = load_policy(path)
    except PolicyError as e:
        print(f"INVALID {path}: {e}", file=sys.stderr)
        return 1
    if a.cmd == "validate":
        n = sum(len(r[d]) for cats in policy["agents"].values() for r in cats.values() for d in ("allow", "ask", "deny"))
        print(f"OK {path}: {len(policy['agents'])} agent sections, {n} rules, default={policy['default']}")
        return 0
    try:
        tool_input = json.loads(a.input)
    except json.JSONDecodeError as e:
        print(f"--input is not valid JSON: {e}", file=sys.stderr)
        return 2
    result = evaluate(policy, a.tool, tool_input, a.agent, os.path.realpath(a.cwd))
    if a.json:
        print(json.dumps({"decision": result.decision, "reason": result.reason,
                          "checks": [c.__dict__ for c in result.checks]}, indent=2))
    else:
        print(f"{result.decision.upper()}  ({a.tool} as agent '{a.agent}', policy {path})")
        for ch in result.checks:
            print(f"  {ch.decision:<5} {ch.category:<8} {_short(ch.subject, 70):<70} {ch.rule}")
        if result.reason:
            print(result.reason)
    return 0


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:] or ["hook"]))

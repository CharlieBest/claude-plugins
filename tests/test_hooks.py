"""Hook scripts are run exactly as Claude Code runs them: JSON on stdin, decision on stdout."""

import json
import os
import subprocess
import sys
from pathlib import Path

PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
GATE = PLUGINS / "ai-safety-gate/scripts"
sys.path.insert(0, str(GATE))
import patterns  # noqa: E402


def run(script: Path, event: dict, **env) -> dict | None:
    e = {**os.environ, **{f"CLAUDE_PLUGIN_OPTION_{k.upper()}": v for k, v in env.items()}}
    r = subprocess.run([sys.executable, str(script)], input=json.dumps(event), capture_output=True, text=True, env=e, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout) if r.stdout.strip() else None


# ---------- detectors ----------
def test_secret_patterns():
    assert {h.kind for h in patterns.find_secrets("key AKIAABCDEFGHIJKLMNOP")} == {"AWS access key"}
    assert patterns.find_secrets("export ANTHROPIC_API_KEY=sk-ant-api03-abcdefghijklmnopqrstuvwxyz")
    assert patterns.find_secrets("-----BEGIN OPENSSH PRIVATE KEY-----")
    assert patterns.find_secrets("postgres://admin:S3cr3tPass@db.internal:5432/app")
    assert patterns.find_secrets('password = "Xk9#mQ2!vL8@pR4z"')
    # placeholders and low-entropy values are not secrets
    assert not patterns.find_secrets('api_key = "your-api-key-here"')
    assert not patterns.find_secrets("password=${DB_PASSWORD}")
    assert not patterns.find_secrets("token: xxxxxxxxxxxxxxxx")


def test_pii_patterns():
    kinds = {h.kind for h in patterns.find_pii("Email asha.patel@gmail.com, mobile 07700 900101, card 4111 1111 1111 1111, NI AB 12 34 56 C")}
    assert kinds == {"email address", "UK phone number", "payment card number", "UK National Insurance number"}
    assert not patterns.find_pii("order 4111 1111 1111 1112 and test@example.com")  # bad Luhn, example domain
    assert not patterns.find_pii("events@copperlantern.co.uk", allow={"events@copperlantern.co.uk"})


# ---------- prompt guard ----------
def test_prompt_guard_blocks_secrets_always():
    out = run(GATE / "prompt_guard.py", {"prompt": "why does this fail? OPENAI_API_KEY=sk-proj-abcdefghijklmnopqrstuvwx1234"}, pii_mode="off")
    assert out["decision"] == "block"
    assert "OpenAI API key" in out["reason"] and "abcdefghij" not in out["reason"]


def test_prompt_guard_pii_modes():
    prompt = {"prompt": "Write to asha.patel@gmail.com about her booking"}
    warn = run(GATE / "prompt_guard.py", prompt, pii_mode="warn")
    assert "systemMessage" in warn and "decision" not in warn
    assert "personal data" in warn["hookSpecificOutput"]["additionalContext"]
    assert run(GATE / "prompt_guard.py", prompt, pii_mode="block")["decision"] == "block"
    assert run(GATE / "prompt_guard.py", prompt, pii_mode="off") is None
    assert run(GATE / "prompt_guard.py", {"prompt": "What are our opening hours?"}) is None


def test_prompt_guard_survives_bad_input():
    r = subprocess.run([sys.executable, str(GATE / "prompt_guard.py")], input="not json", capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout == ""


# ---------- commit guard ----------
def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})


def bash_event(repo, command):
    return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(repo), "hook_event_name": "PreToolUse"}


def test_commit_guard_blocks_staged_secret(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "README.md").write_text("hello\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "init")
    (tmp_path / "config.py").write_text('DB_URL = "postgres://app:Hunter2Pass@10.0.0.5/db"\nDEBUG = True\n')
    git(tmp_path, "add", "config.py")
    out = run(GATE / "commit_guard.py", bash_event(tmp_path, 'git commit -m "add config"'))
    d = out["hookSpecificOutput"]
    assert d["permissionDecision"] == "deny"
    assert "config.py:1" in d["permissionDecisionReason"] and "Hunter2Pass" not in d["permissionDecisionReason"]


def test_commit_guard_allows_clean_and_ignores_other_commands(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "app.py").write_text('API_KEY = os.environ["API_KEY"]\n')
    git(tmp_path, "add", ".")
    assert run(GATE / "commit_guard.py", bash_event(tmp_path, "git commit -m ok")) is None
    assert run(GATE / "commit_guard.py", bash_event(tmp_path, "echo AKIAABCDEFGHIJKLMNOP")) is None


def test_commit_guard_checks_unstaged_with_dash_a(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "a.txt").write_text("x\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "init")
    (tmp_path / "a.txt").write_text("x\naws = AKIAABCDEFGHIJKLMNOP\n")
    assert run(GATE / "commit_guard.py", bash_event(tmp_path, "git commit -m wip")) is None  # nothing staged
    out = run(GATE / "commit_guard.py", bash_event(tmp_path, 'git commit -am "wip"'))
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_commit_guard_respects_gitleaksignore(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "fixture.txt").write_text("AKIAABCDEFGHIJKLMNOP\n")
    (tmp_path / ".gitleaksignore").write_text("fixture.txt\n")
    git(tmp_path, "add", ".")
    assert run(GATE / "commit_guard.py", bash_event(tmp_path, "git commit -m x")) is None


# ---------- eval reminder ----------
def test_eval_reminder():
    script = PLUGINS / "eval-driven-dev/scripts/eval_reminder.py"
    out = run(script, {"tool_name": "Edit", "tool_input": {"file_path": "/repo/app/prompts/system_prompt.md"}})
    assert "/eval-driven-dev:eval" in out["hookSpecificOutput"]["additionalContext"]
    assert run(script, {"tool_name": "Edit", "tool_input": {"file_path": "/repo/README.md"}}) is None

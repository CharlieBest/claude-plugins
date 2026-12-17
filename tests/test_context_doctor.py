"""context-doctor: each check fires on a broken fixture and stays quiet on a clean one."""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("context_doctor", ROOT / "plugins/context-doctor/scripts/context_doctor.py")
cd = importlib.util.module_from_spec(spec)
sys.modules["context_doctor"] = cd
spec.loader.exec_module(cd)


def ids(report):
    return {f["id"] for f in report["findings"]}


def broken_repo(tmp_path: Path) -> Path:
    (tmp_path / ".claude/skills/pdf-tool").mkdir(parents=True)
    (tmp_path / ".claude/agents").mkdir()
    (tmp_path / ".claude/commands").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "CLAUDE.md").write_text(
        "# Project\n@docs/missing.md\n- Use npm. Run `npm run lint` before committing.\n"
        "- Always use tabs for indentation in Go files.\n- Run `make check`.\n- Entry point is `src/server/main.py`.\n"
        "- key sk-ant-api03-abcdefghijklmnopqrstuvwxyz012345\n- Prefer small focused pull requests with clear titles.\n")
    (tmp_path / "docs/CLAUDE.md").write_text("- Never use tabs for indentation in Go files.\n- Prefer small focused pull requests with clear titles.\n")
    (tmp_path / "package.json").write_text('{"scripts": {"test": "jest"}}')
    (tmp_path / "pnpm-lock.yaml").write_text("")
    (tmp_path / "Makefile").write_text("test:\n\tgo test ./...\n")
    (tmp_path / ".claude/skills/pdf-tool/SKILL.md").write_text("---\nname: PDF Tool\ndescription: pdf stuff\n---\nSee [ref](reference.md)\n")
    (tmp_path / ".claude/agents/reviewer.md").write_text("---\nname: reviewer\ndescription: reviews code\ntools: Read, Bash\n---\nx\n")
    (tmp_path / ".claude/commands/go.md").write_text("do things\n")
    (tmp_path / ".claude/settings.json").write_text(json.dumps({"hooks": {
        "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 .claude/hooks/guard.py"}]}],
        "PostToolUse2": []}}))
    return tmp_path


def test_broken_repo_finds_everything(tmp_path):
    report = cd.Doctor(broken_repo(tmp_path)).run()
    assert ids(report) >= {"CD002", "CD003", "CD004", "CD005", "CD006", "CD008", "CD009", "CD010", "CD011", "CD012"}
    msgs = " | ".join(f["message"] for f in report["findings"])
    assert "npm run lint" in msgs and "make check" in msgs and "pnpm-lock.yaml" in msgs
    assert "always use tabs" in msgs and "PostToolUse2" in msgs and "guard.py" in msgs
    assert report["score"] < 50


def test_bloat(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("Some guidance line number here.\n" * 1500)
    f = [x for x in cd.Doctor(tmp_path).run()["findings"] if x["id"] == "CD001"]
    assert f and f[0]["severity"] == "high"


def test_clean_repo(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src/app.py").write_text("")
    (tmp_path / "package.json").write_text('{"scripts": {"lint": "eslint ."}}')
    (tmp_path / "pnpm-lock.yaml").write_text("")
    (tmp_path / "CLAUDE.md").write_text("- Use pnpm. Run `pnpm run lint`.\n- Code lives in `src/app.py`.\n")
    skill = tmp_path / ".claude/skills/release-notes"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: release-notes\ndescription: Writes release notes from merged PRs and the changelog. "
                                    "Use when asked for release notes, a changelog entry or what shipped.\n---\nSteps.\n")
    report = cd.Doctor(tmp_path).run()
    assert report["findings"] == [] and report["score"] == 100


def test_plugin_hooks_resolve_plugin_root(tmp_path):
    plug = tmp_path / "plugins/p"
    (plug / ".claude-plugin").mkdir(parents=True)
    (plug / ".claude-plugin/plugin.json").write_text("{}")
    (plug / "hooks").mkdir()
    (plug / "scripts").mkdir()
    (plug / "scripts/ok.py").write_text("")
    (plug / "hooks/hooks.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": 'python3 "${CLAUDE_PLUGIN_ROOT}"/scripts/ok.py'},
        {"type": "command", "command": 'python3 "${CLAUDE_PLUGIN_ROOT}"/scripts/gone.py'}]}]}}))
    msgs = [f["message"] for f in cd.Doctor(tmp_path).run()["findings"]]
    assert any("gone.py" in m for m in msgs) and not any("ok.py" in m for m in msgs)


def test_cli_exit_codes(tmp_path, capsys):
    repo = broken_repo(tmp_path)
    assert cd.main([str(repo)]) == 1
    capsys.readouterr()
    assert cd.main([str(repo), "--fail-on", "never", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["score"] < 50

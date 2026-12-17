"""interview-prep scorecards and dotfiles-agent plan/apply/restore, against a temporary HOME."""

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "plugins"


def load(rel):
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = mod
    spec.loader.exec_module(mod)
    return mod


sc = load("interview-prep/scripts/scorecard.py")
dot = load("dotfiles-agent/scripts/dotfiles.py")


# ---------- interview-prep
def test_rubrics_are_well_formed():
    assert set(sc.rubric_names()) == {"coding", "fde", "platform", "system-design"}
    for name in sc.rubric_names():
        r = sc.load_rubric(name)
        ids = [d["id"] for d in r["dimensions"]]
        assert len(ids) == len(set(ids)) >= 6
        for d in r["dimensions"]:
            assert set(d["levels"]) == {"1", "2", "3", "4"} and d["weight"] > 0


def all_scores(name, v):
    return {d["id"]: v for d in sc.load_rubric(name)["dimensions"]}


def test_scoring_and_verdicts():
    r = sc.load_rubric("fde")
    assert sc.score(r, all_scores("fde", 4))["verdict"] == "Strong hire"
    assert sc.score(r, all_scores("fde", 3))["verdict"] == "Hire"
    s = all_scores("fde", 3.5)
    s["ai_judgement"] = 1
    res = sc.score(r, s)
    assert res["verdict"] == "Leaning no hire" and res["red_flags"] == ["ai_judgement"]  # a 1 caps the verdict
    assert res["focus"][0]["id"] == "ai_judgement" and res["focus"][0]["next_level"] == r["dimensions"][2]["levels"]["2"]
    with pytest.raises(sc.ScoreError, match="missing"):
        sc.score(r, {"discovery": 3})
    bad = all_scores("fde", 3)
    bad["discovery"] = 5
    with pytest.raises(sc.ScoreError):
        sc.score(r, bad)


def test_history_trends(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("INTERVIEW_PREP_HOME", str(tmp_path))
    for v in (2, 2, 2.5, 3, 3.5):
        s = all_scores("platform", v)
        s["cost"] = 2
        assert sc.main(["score", "--rubric", "platform", "--scores", json.dumps(s), "--save"]) == 0
    h = sc.history("platform")["by_rubric"]["platform"]
    assert h["sessions"] == 5 and h["dimensions"]["devex"]["arrow"] == "↑" and h["dimensions"]["cost"]["arrow"] == "→"
    assert h["practise_next"][0]["id"] == "cost"
    capsys.readouterr()
    assert sc.main(["history"]) == 0 and "Practise next: Cost awareness" in capsys.readouterr().out


# ---------- dotfiles
@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    repo = tmp_path / "dotfiles"
    home.mkdir()
    (repo / "shell").mkdir(parents=True)
    (repo / "config/nvim").mkdir(parents=True)
    (repo / "shell/.zshrc").write_text("export EDITOR=nvim\n")
    (repo / "git").mkdir()
    (repo / "git/.gitconfig").write_text("[user]\n  email = me@example.com\n")
    (repo / "config/nvim/init.lua").write_text("-- nvim\n")
    (repo / ".ssh").mkdir()
    (repo / ".ssh/id_ed25519").write_text("nope")
    monkeypatch.setenv("HOME", str(home))
    return home, repo


def write_manifest(repo, extra=""):
    (repo / "dotfiles.toml").write_text('[links]\n"shell/.zshrc" = "~/.zshrc"\n"config/nvim" = "~/.config/nvim"\n'
                                        '"git/.gitconfig" = "~/.gitconfig"\n' + extra)


def test_scan_proposes_and_warns(env):
    home, repo = env
    text, warnings = dot.scan(repo)
    assert '"shell/.zshrc" = "~/.zshrc"' in text and '"config/nvim" = "~/.config/nvim"' in text
    assert '"git/.gitconfig" = "~/.gitconfig"' in text and "id_ed25519" not in text
    assert any("secrets" in w for w in warnings)


def test_plan_apply_restore(env):
    home, repo = env
    write_manifest(repo, '[[packages]]\nname = "definitely-not-installed-tool"\n'
                         '[[steps]]\nname = "marker"\ncheck = "touch ' + str(home) + '/ran-check"\nrun = "echo hi"\n')
    (home / ".zshrc").write_text("# my local tweaks\n")
    steps = {s.target: s for s in dot.plan(repo)}
    assert steps[str(home / ".zshrc")].action == "replace"
    assert steps[str(home / ".config/nvim")].action == "create"
    assert steps["definitely-not-installed-tool"].action == "install"
    assert steps["marker"].action == "run" and not (home / "ran-check").exists()  # plan never runs repo commands
    _, backup = dot.apply(repo, stamp="t1")
    assert (home / ".zshrc").is_symlink() and (home / ".zshrc").read_text() == "export EDITOR=nvim\n"
    assert (backup / ".zshrc").read_text() == "# my local tweaks\n"
    assert all(s.action == "ok" for s in dot.plan(repo) if s.kind == "link")
    assert dot.apply(repo)[1] is None  # idempotent
    log = dot.restore("latest")
    assert not (home / ".zshrc").is_symlink() and (home / ".zshrc").read_text() == "# my local tweaks\n"
    assert not (home / ".config/nvim").exists() and any("restored" in line for line in log)
    with pytest.raises(dot.DotfilesError):
        dot.restore("latest")  # already restored


def test_relink_and_doctor(env):
    home, repo = env
    write_manifest(repo)
    os.symlink(repo / "shell", home / ".zshrc")  # points somewhere else
    os.symlink(home / "gone", home / ".broken")
    assert {s.target: s.action for s in dot.plan(repo)}[str(home / ".zshrc")] == "relink"
    issues = dot.doctor(repo)
    assert any("broken symlink" in i for i in issues)
    dot.apply(repo, stamp="t2")
    dot.restore("t2")
    assert os.readlink(home / ".zshrc") == str(repo / "shell")


def test_manifest_guards(env):
    home, repo = env
    (repo / "dotfiles.toml").write_text('[links]\n"shell/.zshrc" = "/etc/zshrc"\n')
    with pytest.raises(dot.DotfilesError, match="inside your home"):
        dot.plan(repo)
    (repo / "dotfiles.toml").write_text('[links]\n"../outside" = "~/.x"\n')
    with pytest.raises(dot.DotfilesError, match="inside the repo"):
        dot.plan(repo)
    (repo / "dotfiles.toml").unlink()
    with pytest.raises(dot.DotfilesError, match="scan"):
        dot.plan(repo)

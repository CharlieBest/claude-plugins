"""homelab: compose linter rules and backup checker."""

import importlib.util
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "plugins/homelab"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


lint = load("compose_lint")
bc = load("backup_check")
yaml = pytest.importorskip("yaml")


def rules(doc):
    return {(f.rule, f.service) for f in lint.lint(yaml.safe_load(doc))}


BAD = """
services:
  portainer:
    image: portainer/portainer-ce
    volumes: [/var/run/docker.sock:/var/run/docker.sock]
    labels:
      - traefik.http.routers.portainer.rule=Host(`portainer.home.lan`)
  db:
    image: postgres:latest
    ports: ["5432:5432"]
    environment:
      POSTGRES_PASSWORD: hunter2hunter2
  cache:
    image: redis:7.4
    ports: ["127.0.0.1:6379:6379"]
    privileged: true
    network_mode: host
    restart: always
    healthcheck: {test: ["CMD", "redis-cli", "ping"]}
"""


def test_bad_stack():
    r = rules(BAD)
    for expected in [("HL001", "portainer"), ("HL005", "portainer"), ("HL010", "portainer"), ("HL011", "portainer"),
                     ("HL001", "db"), ("HL006", "db"), ("HL007", "db"), ("HL008", "db"),
                     ("HL004", "cache"), ("HL008", "cache"), ("HL009", "cache")]:
        assert expected in r, expected
    assert ("HL006", "cache") not in r  # bound to localhost is fine
    assert ("HL002", "cache") not in r and ("HL003", "cache") not in r


def test_templates_are_clean():
    for t in (ROOT / "skills/docker-stacks/templates").glob("*.yaml"):
        sev = {f.severity for f in lint.lint(yaml.safe_load(t.read_text()))}
        assert not sev & {"high", "medium", "low"}, t.name


def test_env_forms_and_safe_secrets():
    r = rules("""
services:
  app:
    image: app:1.2
    restart: unless-stopped
    environment:
      - DB_PASSWORD=${DB_PASSWORD}
      - API_KEY_FILE=/run/secrets/api_key
      - SECRET_TOKEN=abc123realvalue
""")
    assert r == {("HL003", "app"), ("HL007", "app")}


def test_ports_parsing():
    got = lint.parse_ports(["8080:80", "127.0.0.1:5432:5432", "5432", "[::1]:6379:6379", {"target": 80, "published": 8081}])
    assert [(p["host_ip"], p["published"], p["target"]) for p in got] == [
        ("", "8080", "80"), ("127.0.0.1", "5432", "5432"), ("", "", "5432"), ("::1", "6379", "6379"), ("", "8081", "80")]


# ---------- backups
def touch(path: Path, size: int, mtime: float | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0" * size)
    if mtime:
        os.utime(path, (mtime, mtime))


def vz(d: Path, kind: str, vmid: int, when: datetime, size: int):
    touch(d / f"vzdump-{kind}-{vmid}-{when:%Y_%m_%d-%H_%M_%S}.vma.zst", size)
    touch(d / f"vzdump-{kind}-{vmid}-{when:%Y_%m_%d-%H_%M_%S}.log", 10)


def test_backup_check(tmp_path, monkeypatch, capsys):
    now = datetime(2026, 12, 17, 10, 0).timestamp()
    d = tmp_path / "dump"
    mb = 1_048_576
    vz(d, "qemu", 100, datetime(2026, 12, 16, 2, 0), 40 * mb)
    vz(d, "qemu", 100, datetime(2026, 12, 17, 2, 0), 41 * mb)    # OK
    vz(d, "lxc", 110, datetime(2026, 12, 10, 2, 0), 8 * mb)      # STALE
    vz(d, "qemu", 120, datetime(2026, 12, 16, 2, 0), 50 * mb)
    vz(d, "qemu", 120, datetime(2026, 12, 17, 2, 0), 5 * mb)     # SHRANK
    groups = {g.key: g for g in bc.evaluate(bc.scan([d], None), 26, 1, 0.5, ["100", "110", "120", "130"], now)}
    assert groups["VM 100"].ok and groups["VM 100"].count == 2
    assert any("STALE" in p for p in groups["CT 110"].problems)
    assert any("SHRANK" in p for p in groups["VM 120"].problems)
    assert any("MISSING" in p for p in groups["VMID 130"].problems)
    monkeypatch.setenv("BACKUP_CHECK_NOW", str(now))
    assert bc.main([str(d), "--expect-vmids", "100"]) == 1  # 110 and 120 still fail
    assert "VM 100" in capsys.readouterr().out


def test_backup_check_plain_files(tmp_path, monkeypatch):
    now = time.time()
    touch(tmp_path / "db/app-2026-12-17.sql.zst", 2_000_000, now - 3600)
    touch(tmp_path / "db/app-2026-12-16.sql.zst", 2_100_000, now - 90000)
    touch(tmp_path / "db/notes.txt", 5, now)
    monkeypatch.setenv("BACKUP_CHECK_NOW", str(now))
    assert bc.main([str(tmp_path / "db"), "--pattern", "*.sql.zst"]) == 0
    assert bc.main([str(tmp_path / "db"), "--pattern", "*.sql.zst", "--min-size-mb", "5"]) == 1
    assert bc.main([str(tmp_path / "not-mounted")]) == 1

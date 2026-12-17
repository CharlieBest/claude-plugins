#!/usr/bin/env python3
"""compose_lint.py: security and reliability lint for Docker Compose files in a homelab.

    compose_lint.py docker-compose.yml [more.yml ...] [--json] [--fail-on high|medium|low|never]

Reads YAML with PyYAML if it's installed; otherwise asks `docker compose config --format json`
to render the file. Exit code 1 when a finding at or above --fail-on (default: high) exists.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SEVERITY = {"high": 3, "medium": 2, "low": 1, "info": 0}
DB_PORTS = {5432: "PostgreSQL", 3306: "MySQL/MariaDB", 6379: "Redis", 27017: "MongoDB", 9200: "Elasticsearch",
            5984: "CouchDB", 11211: "Memcached", 8086: "InfluxDB", 1433: "SQL Server", 9000: "MinIO/Portainer API"}
ADMIN_PORTS = {2375: "Docker API (unauthenticated)", 2376: "Docker API", 9443: "Portainer", 8006: "Proxmox UI",
               8080: "Traefik dashboard / admin UI", 3000: "admin UI"}
DB_IMAGES = ("postgres", "mysql", "mariadb", "mongo", "redis", "influxdb", "couchdb", "elasticsearch", "timescale", "clickhouse")
SECRET_KEY = re.compile(r"(PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|PRIVATE_KEY|ACCESS_KEY)", re.I)
SAFE_SECRET_VALUE = re.compile(r"^\$\{[^}]+\}$|^\$[A-Z_]+$|^/run/secrets/|_FILE$")


@dataclass
class Finding:
    rule: str
    severity: str
    service: str
    message: str
    fix: str


def load(path: Path) -> dict:
    try:
        import yaml  # type: ignore
        return yaml.safe_load(path.read_text()) or {}
    except ImportError:
        pass
    docker = shutil.which("docker")
    if not docker:
        raise SystemExit("compose_lint needs PyYAML (pip install pyyaml) or the docker CLI to read compose files")
    r = subprocess.run([docker, "compose", "-f", str(path), "config", "--format", "json", "--no-interpolate"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"docker compose config failed: {r.stderr.strip()}")
    return json.loads(r.stdout)


def env_items(env) -> list[tuple[str, str | None]]:
    if isinstance(env, dict):
        return [(str(k), None if v is None else str(v)) for k, v in env.items()]
    out = []
    for item in env or []:
        k, sep, v = str(item).partition("=")
        out.append((k, v if sep else None))
    return out


def parse_ports(ports) -> list[dict]:
    """Normalise short and long port syntax to {host_ip, published, target}."""
    out = []
    for p in ports or []:
        if isinstance(p, dict):
            out.append({"host_ip": p.get("host_ip", ""), "published": str(p.get("published", "")), "target": str(p.get("target", ""))})
            continue
        s = str(p).split("/")[0].strip()
        if s.startswith("["):  # [::1]:5432:5432
            ip, _, rest = s[1:].partition("]")
            pub, _, tgt = rest.lstrip(":").rpartition(":")
        else:
            parts = s.split(":")
            tgt = parts[-1]
            pub = parts[-2] if len(parts) >= 2 else ""
            ip = ":".join(parts[:-2])
        out.append({"host_ip": ip, "published": pub, "target": tgt})
    return out


def first_port(s: str) -> int | None:
    m = re.match(r"\d+", s or "")
    return int(m.group(0)) if m else None


def labels(svc) -> dict:
    lab = svc.get("labels") or {}
    if isinstance(lab, list):
        lab = dict(str(x).partition("=")[::2] for x in lab)
    return {str(k): str(v) for k, v in lab.items()}


def lint(doc: dict) -> list[Finding]:
    out: list[Finding] = []
    services = (doc or {}).get("services") or {}
    if not services:
        return [Finding("HL000", "medium", "-", "no services found", "Check this is a compose file.")]
    for name, svc in services.items():
        svc = svc or {}
        image = str(svc.get("image", ""))
        base = image.split("@")[0]
        repo = base.rsplit("/", 1)[-1]
        tag = repo.split(":", 1)[1] if ":" in repo else ""
        add = lambda *a: out.append(Finding(a[0], a[1], name, a[2], a[3]))  # noqa: E731

        if image and "@sha256:" not in image and tag in ("", "latest"):
            add("HL001", "medium", f"image '{image}' is unpinned ({'no tag' if not tag else ':latest'}), so an update can break or change it silently",
                f"Pin a version tag (e.g. {repo.split(':')[0]}:<version>) and update deliberately; Renovate or Diun can tell you when there's a new one.")
        if not svc.get("restart") and not (svc.get("deploy") or {}).get("restart_policy"):
            add("HL002", "low", "no restart policy, so it stays down after a crash or reboot", "Add restart: unless-stopped")
        if not svc.get("healthcheck") and not image.startswith(("traefik", "tailscale")):
            add("HL003", "info", "no healthcheck, so depends_on and monitoring can't tell if it's actually working",
                "Add a healthcheck (test, interval, retries) and use depends_on: condition: service_healthy")
        if svc.get("privileged"):
            add("HL004", "high", "runs privileged: full access to the host's devices and kernel",
                "Remove privileged and grant only what's needed with cap_add / devices.")
        for cap in svc.get("cap_add") or []:
            if str(cap).upper() in ("SYS_ADMIN", "ALL", "SYS_MODULE", "SYS_PTRACE"):
                add("HL004", "high", f"cap_add {cap} is close to privileged", "Drop it unless the container really needs it.")
        for vol in svc.get("volumes") or []:
            src = vol.get("source", "") if isinstance(vol, dict) else str(vol).split(":")[0]
            ro = (vol.get("read_only") if isinstance(vol, dict) else str(vol).endswith(":ro"))
            if src in ("/var/run/docker.sock", "/run/docker.sock"):
                if "socket-proxy" in image and ro:
                    continue  # that's the recommended pattern
                if ro:
                    add("HL005", "medium", "mounts the Docker socket read-only. Read-only still exposes every container's config and secrets",
                        "Put a socket proxy (tecnativa/docker-socket-proxy) in front and allow only what's needed.")
                else:
                    add("HL005", "high", "mounts the Docker socket read-write, so anyone who compromises this container owns the host",
                        "Use a docker-socket-proxy with only the API sections it needs, or mount :ro at minimum.")
            elif src in ("/", "/etc", "/root", "/home") and not ro:
                add("HL005", "high", f"mounts host path {src} read-write", "Mount only the folder it needs, read-only where possible.")
        for p in parse_ports(svc.get("ports")):
            port = first_port(p["target"])
            public = p["host_ip"] in ("", "0.0.0.0", "::")
            if public and port in DB_PORTS:
                add("HL006", "high", f"{DB_PORTS[port]} port {p['published'] or port} is published on all interfaces",
                    f"Remove the ports entry and reach it over the compose network, or bind to 127.0.0.1:{p['published'] or port}:{port}.")
            elif public and port in (2375, 2376):
                add("HL006", "high", f"{ADMIN_PORTS[port]} is published on all interfaces", "Never publish the Docker API; use SSH or a socket proxy.")
        if svc.get("network_mode") == "host":
            add("HL009", "medium", "network_mode: host bypasses Docker's network isolation and port mapping",
                "Use a bridge network unless it needs host networking (e.g. Home Assistant discovery); document why if so.")
        for k, v in env_items(svc.get("environment")):
            if SECRET_KEY.search(k) and v and not SAFE_SECRET_VALUE.search(v) and not k.endswith("_FILE"):
                add("HL007", "high", f"secret {k} is written in the compose file", "Move it to an .env file kept out of git (${" + k + "}) or Docker secrets (" + k + "_FILE).")
        is_db = any(repo.split(":")[0].startswith(db) for db in DB_IMAGES)
        if is_db and not svc.get("volumes"):
            add("HL008", "high", f"{repo.split(':')[0]} has no volume, so its data is lost when the container is recreated",
                "Add a named volume for the data directory and include it in backups.")
        lab = labels(svc)
        routers = {m.group(1) for k in lab for m in [re.match(r"traefik\.http\.routers\.([^.]+)\.rule$", k)] if m}
        if lab.get("traefik.enable", "true").lower() != "false":
            for r in sorted(routers):
                entry = lab.get(f"traefik.http.routers.{r}.entrypoints", "")
                has_tls = any(k.startswith(f"traefik.http.routers.{r}.tls") for k in lab)
                if not has_tls and "websecure" not in entry and "https" not in entry:
                    add("HL010", "medium", f"Traefik router '{r}' serves plain HTTP",
                        f"Add traefik.http.routers.{r}.entrypoints=websecure and traefik.http.routers.{r}.tls.certresolver=<resolver>.")
                if lab.get("traefik.http.routers." + r + ".middlewares", "") == "" and re.search(r"(admin|portainer|proxmox|dashboard|traefik)", r + lab.get(f"traefik.http.routers.{r}.rule", ""), re.I):
                    add("HL011", "medium", f"admin router '{r}' has no middleware (no auth or IP allow-list)",
                        "Add an auth middleware (Authelia/Authentik/basicauth) or an ipallowlist for your LAN/Tailscale range.")
        if lab.get("traefik.http.routers.api.service") == "api@internal" or "--api.insecure=true" in " ".join(map(str, svc.get("command") or [])):
            add("HL011", "high", "the Traefik dashboard is exposed without auth (api.insecure)",
                "Remove --api.insecure and route the dashboard through websecure with an auth middleware.")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Lint Docker Compose files for homelab security and reliability")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--fail-on", choices=["high", "medium", "low", "never"], default="high")
    a = ap.parse_args(argv)
    report = {}
    for f in a.files:
        report[f] = [asdict(x) for x in sorted(lint(load(Path(f))), key=lambda x: (-SEVERITY[x.severity], x.service))]
    if a.json:
        print(json.dumps(report, indent=2))
    else:
        for f, items in report.items():
            counts = {s: sum(1 for i in items if i["severity"] == s) for s in ("high", "medium", "low", "info")}
            print(f"## {f}: {counts['high']} high, {counts['medium']} medium, {counts['low']} low, {counts['info']} info")
            for i in items:
                print(f"- [{i['severity'].upper()}] {i['rule']} {i['service']}: {i['message']}\n    fix: {i['fix']}")
    worst = max((SEVERITY[i["severity"]] for items in report.values() for i in items), default=-1)
    return 1 if a.fail_on != "never" and worst >= SEVERITY[a.fail_on] else 0


if __name__ == "__main__":
    sys.exit(main())

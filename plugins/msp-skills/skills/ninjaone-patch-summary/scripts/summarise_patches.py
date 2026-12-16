#!/usr/bin/env python3
"""Summarise a NinjaOne patch export CSV per organisation. Standard library only.

usage: summarise_patches.py export.csv [--org NAME] [--stale-days 30] [--today YYYY-MM-DD] [--json]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime

COLUMNS = {
    "device": ["device", "device name", "devicename", "system name", "computer", "hostname", "node"],
    "org": ["organization", "organisation", "org", "client", "customer"],
    "patch": ["patch", "patch name", "title", "kb", "update", "name"],
    "severity": ["severity", "classification", "category", "type", "impact"],
    "status": ["status", "state", "patch status", "result"],
    "last_contact": ["last contact", "last online", "last seen", "last check-in", "last update"],
    "reboot": ["reboot", "reboot required", "pending reboot", "needs reboot"],
}
CRITICAL = re.compile(r"critical|security", re.I)
FAILED = re.compile(r"fail|error", re.I)
PENDING = re.compile(r"pending|approved|available|missing|not installed|scheduled", re.I)
INSTALLED = re.compile(r"install(ed)?$|success|complete", re.I)
REBOOT = re.compile(r"reboot|restart", re.I)
TRUE = re.compile(r"^(yes|true|1|y)$", re.I)


def map_columns(headers: list[str]) -> tuple[dict[str, str], list[str]]:
    norm = {h.strip().lower(): h for h in headers}
    found, missing = {}, []
    for key, names in COLUMNS.items():
        hit = next((norm[n] for n in names if n in norm), None)
        if hit is None:  # substring fallback, e.g. "Device Display Name"
            hit = next((orig for low, orig in norm.items() if any(n in low for n in names)), None)
        if hit:
            found[key] = hit
        elif key in ("device", "status"):
            missing.append(key)
    return found, missing


def parse_date(s: str) -> date | None:
    s = (s or "").strip()
    fmts = ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%m/%d/%Y %I:%M %p")
    for cand in (s, s[:19], s[:16], s[:10]):
        for fmt in fmts:
            try:
                return datetime.strptime(cand, fmt).date()
            except ValueError:
                continue
    return None


def summarise(rows: list[dict], cols: dict[str, str], stale_days: int, today: date, only_org: str | None = None) -> dict:
    orgs: dict[str, dict] = defaultdict(lambda: {"devices": set(), "noncompliant": set(), "failed": [], "reboot": set(), "stale": {}, "kb_failures": defaultdict(set)})
    for r in rows:
        get = lambda k: (r.get(cols[k], "") if k in cols else "").strip()  # noqa: E731
        org = get("org") or "Unknown"
        if only_org and org.lower() != only_org.lower():
            continue
        dev, patch, sev, status = get("device"), get("patch"), get("severity"), get("status")
        if not dev:
            continue
        o = orgs[org]
        o["devices"].add(dev)
        critical = bool(CRITICAL.search(sev)) or bool(CRITICAL.search(patch))
        if FAILED.search(status):
            o["failed"].append({"device": dev, "patch": patch, "severity": sev or "unknown"})
            o["kb_failures"][patch].add(dev)
            if critical:
                o["noncompliant"].add(dev)
        elif PENDING.search(status) and critical:
            o["noncompliant"].add(dev)
        if REBOOT.search(status) or TRUE.match(get("reboot")):
            o["reboot"].add(dev)
        seen = parse_date(get("last_contact"))
        if seen and (today - seen).days > stale_days:
            o["stale"][dev] = (today - seen).days

    out = {}
    for org, o in sorted(orgs.items()):
        n = len(o["devices"])
        crit_failed = [f for f in o["failed"] if CRITICAL.search(f["severity"]) or CRITICAL.search(f["patch"])]
        out[org] = {
            "devices": n,
            "compliant": n - len(o["noncompliant"]),
            "compliance_pct": round(100 * (n - len(o["noncompliant"])) / n, 1) if n else 100.0,
            "failed_critical": crit_failed,
            "failed_other": [f for f in o["failed"] if f not in crit_failed],
            "pending_reboot": sorted(o["reboot"]),
            "stale_devices": dict(sorted(o["stale"].items(), key=lambda kv: -kv[1])),
            "repeated_failures": {kb: sorted(devs) for kb, devs in o["kb_failures"].items() if len(devs) >= 2},
        }
    return out


def to_markdown(summary: dict, stale_days: int) -> str:
    lines = []
    for org, s in summary.items():
        lines += [f"## {org}", f"**{s['compliant']}/{s['devices']} devices compliant ({s['compliance_pct']}%)**", ""]
        if s["failed_critical"]:
            lines.append("**Failed critical/security patches**")
            lines += [f"- {f['device']}: {f['patch']} ({f['severity']})" for f in s["failed_critical"]]
        if s["repeated_failures"]:
            lines.append("**Same patch failing on several devices (likely one shared cause)**")
            lines += [f"- {kb}: {', '.join(d)}" for kb, d in s["repeated_failures"].items()]
        if s["pending_reboot"]:
            lines.append(f"**Pending reboot:** {', '.join(s['pending_reboot'])}")
        if s["stale_devices"]:
            lines.append(f"**Not seen for over {stale_days} days:** " + ", ".join(f"{d} ({n}d)" for d, n in s["stale_devices"].items()))
        if s["failed_other"]:
            lines.append(f"Other failed updates: {len(s['failed_other'])}")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--org")
    ap.add_argument("--stale-days", type=int, default=30)
    ap.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    with open(a.csv, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        cols, missing = map_columns(reader.fieldnames or [])
        if missing:
            print(f"Could not find columns for: {', '.join(missing)}. Headers were: {reader.fieldnames}", file=sys.stderr)
            return 2
        rows = list(reader)
    today = date.fromisoformat(a.today) if a.today else date.today()
    s = summarise(rows, cols, a.stale_days, today, a.org)
    print(json.dumps(s, indent=2) if a.json else to_markdown(s, a.stale_days))
    return 0


if __name__ == "__main__":
    sys.exit(main())

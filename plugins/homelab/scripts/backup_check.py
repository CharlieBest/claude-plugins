#!/usr/bin/env python3
"""backup_check.py: are the backups actually there, recent and a sensible size?

    backup_check.py DIR [DIR ...] [--max-age-hours 26] [--min-size-mb 1] [--shrink-warn 0.5]
                    [--expect-vmids 100,101,105] [--pattern '*.tar.zst'] [--json]

Understands Proxmox vzdump names (vzdump-qemu-101-2026_12_17-02_00_03.vma.zst) and groups them per guest.
Other files are grouped per directory. Checks per group:
  - newest backup older than --max-age-hours           -> STALE
  - newest backup smaller than --min-size-mb           -> TOO SMALL
  - newest backup < --shrink-warn x the previous one   -> SHRANK (often a failed or partial backup)
  - a VMID in --expect-vmids with no backups at all     -> MISSING
Exit code 1 if anything failed, so it can run from cron or a monitoring check. Standard library only.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

VZDUMP = re.compile(r"^vzdump-(qemu|lxc|openvz)-(\d+)-(\d{4})_(\d{2})_(\d{2})-(\d{2})_(\d{2})_(\d{2})\.(?!log$|notes$)")
SKIP_SUFFIXES = (".log", ".notes", ".tmp", ".part", ".lock")


@dataclass
class Group:
    key: str
    kind: str
    files: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    newest: str | None = None
    newest_age_h: float | None = None
    newest_size_mb: float | None = None
    count: int = 0

    @property
    def ok(self) -> bool:
        return not self.problems


def human_mb(b: int) -> float:
    return round(b / 1_048_576, 1)


def scan(dirs: list[Path], pattern: str | None) -> dict[str, Group]:
    groups: dict[str, Group] = {}
    for d in dirs:
        if not d.is_dir():
            g = groups.setdefault(str(d), Group(str(d), "dir"))
            g.problems.append("directory not found or not readable (is the backup storage mounted?)")
            continue
        for root, _, names in os.walk(d):
            for n in names:
                if n.endswith(SKIP_SUFFIXES) or n.startswith("."):
                    continue
                if pattern and not fnmatch.fnmatch(n, pattern):
                    continue
                p = Path(root) / n
                try:
                    st = p.stat()
                except OSError:
                    continue
                m = VZDUMP.match(n)
                if m:
                    kind, vmid = m.group(1), m.group(2)
                    when = datetime(*map(int, m.groups()[2:])).timestamp()
                    key = f"{'VM' if kind == 'qemu' else 'CT'} {vmid}"
                else:
                    key, kind, when = str(Path(root)), "dir", st.st_mtime
                g = groups.setdefault(key, Group(key, kind))
                g.files.append({"path": str(p), "when": when, "size": st.st_size})
    return groups


def evaluate(groups: dict[str, Group], max_age_h: float, min_size_mb: float, shrink: float, expect: list[str], now: float) -> list[Group]:
    for vmid in expect:
        if not any(k.endswith(f" {vmid}") for k in groups):
            groups[f"VMID {vmid}"] = Group(f"VMID {vmid}", "missing", problems=["MISSING: no backups at all for this guest"])
    for g in groups.values():
        if not g.files:
            if not g.problems:
                g.problems.append("no backup files found")
            continue
        g.files.sort(key=lambda f: f["when"], reverse=True)
        g.count = len(g.files)
        newest = g.files[0]
        g.newest = datetime.fromtimestamp(newest["when"]).strftime("%Y-%m-%d %H:%M")
        g.newest_age_h = round((now - newest["when"]) / 3600, 1)
        g.newest_size_mb = human_mb(newest["size"])
        if g.newest_age_h > max_age_h:
            g.problems.append(f"STALE: newest backup is {g.newest_age_h:.0f} h old (limit {max_age_h:.0f} h)")
        if newest["size"] < min_size_mb * 1_048_576:
            g.problems.append(f"TOO SMALL: newest backup is {g.newest_size_mb} MB (minimum {min_size_mb} MB)")
        if len(g.files) > 1 and g.files[1]["size"] > 0 and newest["size"] < shrink * g.files[1]["size"]:
            g.problems.append(f"SHRANK: {g.newest_size_mb} MB vs {human_mb(g.files[1]['size'])} MB last time; check the job log")
    return sorted(groups.values(), key=lambda g: (g.ok, g.key))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check backup freshness and size")
    ap.add_argument("dirs", nargs="+", type=Path)
    ap.add_argument("--max-age-hours", type=float, default=26)
    ap.add_argument("--min-size-mb", type=float, default=1)
    ap.add_argument("--shrink-warn", type=float, default=0.5)
    ap.add_argument("--expect-vmids", default="")
    ap.add_argument("--pattern")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    expect = [v.strip() for v in a.expect_vmids.split(",") if v.strip()]
    now = float(os.environ.get("BACKUP_CHECK_NOW", time.time()))
    groups = evaluate(scan(a.dirs, a.pattern), a.max_age_hours, a.min_size_mb, a.shrink_warn, expect, now)
    bad = [g for g in groups if not g.ok]
    if a.json:
        print(json.dumps([{k: v for k, v in asdict(g).items() if k != "files"} | {"ok": g.ok} for g in groups], indent=2))
    else:
        print(f"{len(groups) - len(bad)}/{len(groups)} backup sets OK")
        for g in groups:
            status = "OK  " if g.ok else "FAIL"
            detail = f"newest {g.newest} ({g.newest_age_h} h ago, {g.newest_size_mb} MB), {g.count} kept" if g.newest else ""
            print(f"{status} {g.key:<28} {detail}")
            for p in g.problems:
                print(f"     - {p}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

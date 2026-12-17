#!/usr/bin/env python3
"""Change risk scoring (impact x likelihood) -> level, change type, approvals and a hospitality-safe window."""

from __future__ import annotations

import argparse
import json
import sys

CRITICAL = {"epos": 30, "payments": 30, "internet": 25, "wifi": 15, "booking": 20, "phones": 15, "email": 15, "cctv": 10, "other": 5}


def score(users: int, services: list[str], tested: str, rollback: str, vendor_change: bool, in_hours: bool, outage_mins: int, emergency: bool) -> dict:
    impact = min(40, users // 5) + min(45, sum(CRITICAL.get(s, 5) for s in services)) + min(15, outage_mins // 4)
    likelihood = {"none": 40, "lab": 20, "pilot": 10, "done-before": 0}[tested] + {"none": 35, "untested": 20, "tested": 0}[rollback] \
        + (20 if vendor_change else 0) + (15 if in_hours else 0)
    s = round(min(100, impact) * 0.5 + min(100, likelihood) * 0.5)
    level = "Critical" if s >= 70 else "High" if s >= 50 else "Medium" if s >= 30 else "Low"
    if rollback == "none" and level in ("Low", "Medium"):
        level = "High"  # no way back = never low risk
    if emergency:
        ctype = "Emergency"
    elif level == "Low" and tested == "done-before" and rollback == "tested" and not vendor_change:
        ctype = "Standard (pre-approved)"
    else:
        ctype = "Normal (CAB)"
    approvals = {"Low": ["Team lead"], "Medium": ["Team lead", "Client contact"], "High": ["Team lead", "Service manager", "Client contact"],
                 "Critical": ["Service manager", "Technical director", "Client decision-maker"]}[level]
    if emergency:
        approvals = ["On-call manager (verbal, logged)", "Retrospective CAB review within 2 working days"]
    hospitality = any(x in services for x in ("epos", "payments", "wifi", "booking", "internet"))
    window = ("Mon-Wed 02:00-05:00 (after close, before deliveries); never Fri/Sat or bank holiday weekends" if hospitality
              else "Tue-Thu 18:00-21:00 or an agreed out-of-hours slot")
    if emergency:
        window = "As soon as safely possible; tell the venue manager first if during service"
    return {"score": s, "impact": min(100, impact), "likelihood": min(100, likelihood), "level": level, "change_type": ctype,
            "approvals": approvals, "window": window, "notes": [n for n in [
                "No rollback plan: write one, or take a full backup/snapshot and get explicit sign-off." if rollback == "none" else "",
                "Firmware/major version change: check the vendor upgrade path and known issues first." if vendor_change else "",
                "Payments/EPOS affected: arrange a test transaction with the venue before closing the change." if {"epos", "payments"} & set(services) else "",
                "Inside trading hours: get the venue manager's OK and keep the change short." if in_hours else ""] if n]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=1)
    ap.add_argument("--services", default="other")
    ap.add_argument("--tested", choices=["none", "lab", "pilot", "done-before"], default="none")
    ap.add_argument("--rollback", choices=["none", "untested", "tested"], default="untested")
    ap.add_argument("--vendor-change", choices=["yes", "no"], default="no")
    ap.add_argument("--hours", choices=["in", "out"], default="out")
    ap.add_argument("--outage-mins", type=int, default=0)
    ap.add_argument("--emergency", action="store_true")
    a = ap.parse_args(argv)
    r = score(a.users, [s.strip().lower() for s in a.services.split(",") if s.strip()], a.tested, a.rollback,
              a.vendor_change == "yes", a.hours == "in", a.outage_mins, a.emergency)
    print(json.dumps(r, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

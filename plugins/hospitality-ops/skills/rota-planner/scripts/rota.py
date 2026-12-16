#!/usr/bin/env python3
"""Weekly rota planner + UK Working Time Regulations checks. Standard library only.

usage: rota.py staff.csv shifts.csv [--check rota.csv] [--json]
Shifts past midnight (e.g. 18:00-02:00) are handled.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass, field

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def mins(t: str) -> int:
    h, m = t.strip().split(":")
    return int(h) * 60 + int(m)


def span(day: str, start: str, end: str) -> tuple[int, int]:
    """Absolute minutes from Monday 00:00; end rolls into next day if earlier than start."""
    d = DAYS.index(day.strip()[:3].title())
    s, e = mins(start), mins(end)
    if e <= s:
        e += 24 * 60
    return d * 1440 + s, d * 1440 + e


@dataclass
class Staff:
    name: str
    roles: set[str]
    age: int
    rate: float
    max_hours: float
    windows: list[tuple[int, int]] | None  # None = any time
    shifts: list[dict] = field(default_factory=list)

    @property
    def young(self) -> bool:
        return self.age < 18

    def hours(self) -> float:
        return sum((s["end"] - s["start"]) / 60 for s in self.shifts)

    def available(self, start: int, end: int) -> bool:
        if self.windows is None:
            return True
        return any(ws <= start and end <= we for ws, we in self.windows)


def parse_staff(path: str) -> list[Staff]:
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            avail = r.get("available", "any").strip()
            windows = None
            if avail.lower() != "any":
                windows = []
                for part in avail.split(";"):
                    day, times = part.strip().split(" ", 1)
                    a, b = times.split("-")
                    windows.append(span(day, a, b))
            out.append(Staff(r["name"].strip(), {x.strip().lower() for x in r["role"].split(";")}, int(r.get("age") or 18),
                             float(r.get("hourly_rate") or 0), float(r.get("max_hours_week") or 48), windows))
    return out


def parse_shifts(path: str) -> list[dict]:
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            s, e = span(r["day"], r["start"], r["end"])
            for i in range(int(r.get("headcount") or 1)):
                out.append({"day": r["day"].strip()[:3].title(), "role": r["role"].strip().lower(), "start": s, "end": e,
                            "label": f"{r['day'].strip()[:3].title()} {r['start']}-{r['end']}"})
    return sorted(out, key=lambda x: x["start"])


def can_take(p: Staff, sh: dict) -> bool:
    if sh["role"] not in p.roles or not p.available(sh["start"], sh["end"]):
        return False
    length = (sh["end"] - sh["start"]) / 60
    if p.hours() + length > p.max_hours:
        return False
    rest_needed = (12 if p.young else 11) * 60
    for s in p.shifts:
        if s["start"] < sh["end"] and sh["start"] < s["end"]:
            return False  # overlap
        gap = sh["start"] - s["end"] if sh["start"] >= s["end"] else s["start"] - sh["end"]
        if gap < rest_needed:
            return False
    if p.young:
        if overlaps_night(sh["start"], sh["end"]):
            return False  # don't auto-schedule under-18s at night; a manager can still do it deliberately
        day_hours = sum((s["end"] - s["start"]) / 60 for s in p.shifts if s["day"] == sh["day"]) + length
        if day_hours > 8 or p.hours() + length > 40:
            return False
    return True


def plan(staff: list[Staff], shifts: list[dict]) -> list[dict]:
    unfilled = []
    for sh in shifts:
        cands = [p for p in staff if can_take(p, sh)]
        if not cands:
            unfilled.append(sh)
            continue
        # fairness: fewest hours first, then cheapest
        p = min(cands, key=lambda p: (p.hours(), p.rate))
        p.shifts.append(sh)
    return unfilled


def overlaps_night(start: int, end: int) -> bool:
    """Does [start, end) touch any 22:00-06:00 window in the week?"""
    for d in range(-1, 8):
        ws, we = d * 1440 + 22 * 60, (d + 1) * 1440 + 6 * 60
        if start < we and ws < end:
            return True
    return False


def check(staff: list[Staff]) -> list[str]:
    issues = []
    for p in staff:
        ss = sorted(p.shifts, key=lambda s: s["start"])
        rest = 12 if p.young else 11
        for a, b in zip(ss, ss[1:]):
            gap = (b["start"] - a["end"]) / 60
            if gap < rest:
                issues.append(f"{p.name}: only {gap:.1f}h rest between {a['label']} and {b['label']} (needs {rest}h)")
        for s in ss:
            length = (s["end"] - s["start"]) / 60
            if p.young and length > 4.5:
                issues.append(f"BREAK: {p.name} (under 18): {s['label']} is {length:.1f}h - schedule a 30-minute break")
            elif length > 6:
                issues.append(f"BREAK: {p.name}: {s['label']} is {length:.1f}h - schedule a 20-minute break")
            if p.young and overlaps_night(s["start"], s["end"]):
                issues.append(f"{p.name} (under 18): {s['label']} is between 22:00 and 06:00 - check the young-worker night rules")
        if p.young:
            by_day: dict[str, float] = {}
            for s in ss:
                by_day[s["day"]] = by_day.get(s["day"], 0) + (s["end"] - s["start"]) / 60
            for d, h in by_day.items():
                if h > 8:
                    issues.append(f"{p.name} (under 18): {h:.1f}h on {d} (max 8h/day)")
            if p.hours() > 40:
                issues.append(f"{p.name} (under 18): {p.hours():.1f}h this week (max 40h)")
        elif p.hours() > 48:
            issues.append(f"{p.name}: {p.hours():.1f}h this week - over 48h needs a signed opt-out (or averaging)")
        # weekly rest: 24h uninterrupted in the week
        edges = [0] + [x for s in ss for x in (s["start"], s["end"])] + [7 * 1440]
        free = max((edges[i + 1] - edges[i]) for i in range(0, len(edges) - 1, 2)) / 60 if ss else 168
        need = 48 if p.young else 24
        if free < need:
            issues.append(f"{p.name}: longest break this week is {free:.0f}h (needs {need}h weekly rest)")
    return issues


def report(staff, unfilled, issues) -> dict:
    people = {p.name: {"hours": round(p.hours(), 2), "cost": round(p.hours() * p.rate, 2),
                       "shifts": [f"{s['label']} {s['role']}" for s in sorted(p.shifts, key=lambda s: s['start'])]} for p in staff}
    by_day: dict[str, float] = {d: 0.0 for d in DAYS}
    for p in staff:
        for s in p.shifts:
            by_day[s["day"]] += (s["end"] - s["start"]) / 60 * p.rate
    breaks = [i.removeprefix("BREAK: ") for i in issues if i.startswith("BREAK: ")]
    issues = [i for i in issues if not i.startswith("BREAK: ")]
    return {"unfilled": [f"{s['label']} {s['role']}" for s in unfilled], "issues": issues, "breaks": breaks, "people": people,
            "cost_by_day": {d: round(v, 2) for d, v in by_day.items() if v}, "total_cost": round(sum(v["cost"] for v in people.values()), 2)}


def load_existing(staff: list[Staff], path: str):
    """rota.csv: name,day,role,start,end"""
    by_name = {p.name: p for p in staff}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            s, e = span(r["day"], r["start"], r["end"])
            by_name[r["name"].strip()].shifts.append({"day": r["day"].strip()[:3].title(), "role": r["role"].strip().lower(), "start": s, "end": e,
                                                     "label": f"{r['day'].strip()[:3].title()} {r['start']}-{r['end']}"})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("staff")
    ap.add_argument("shifts", nargs="?")
    ap.add_argument("--check", help="check an existing rota instead of planning")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    staff = parse_staff(a.staff)
    unfilled = []
    if a.check:
        load_existing(staff, a.check)
    else:
        if not a.shifts:
            ap.error("shifts.csv is required unless --check is used")
        unfilled = plan(staff, parse_shifts(a.shifts))
    r = report(staff, unfilled, check(staff))
    if a.json:
        print(json.dumps(r, indent=2))
        return 0
    if r["unfilled"]:
        print("UNFILLED SHIFTS"); [print("  -", u) for u in r["unfilled"]]
    if r["issues"]:
        print("WORKING TIME ISSUES"); [print("  -", i) for i in r["issues"]]
    if r["breaks"]:
        print("BREAKS TO SCHEDULE"); [print("  -", b) for b in r["breaks"]]
    print("\nROTA")
    for name, p in r["people"].items():
        print(f"  {name:<14} {p['hours']:>5}h  £{p['cost']:>8.2f}  {'; '.join(p['shifts']) or '-'}")
    print(f"\nTotal labour £{r['total_cost']:.2f}  by day: " + ", ".join(f"{d} £{v:.0f}" for d, v in r["cost_by_day"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())

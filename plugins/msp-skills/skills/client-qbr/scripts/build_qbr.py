#!/usr/bin/env python3
"""QBR numbers from tickets.csv + devices.csv -> markdown. Deterministic: the model writes the story, not the stats."""

from __future__ import annotations

import argparse
import csv
import re
import statistics
import sys
from collections import Counter
from datetime import date, datetime

WIN10_EOS = date(2025, 10, 14)  # Windows 10 end of support
STOP = set("the a an and or to of for in on at is it not with from please issue problem error user users unable cannot can't new request help".split())


def when(s: str) -> datetime | None:
    s = (s or "").strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(s[:19], fmt)
        except ValueError:
            continue
    return None


def yes(v: str) -> bool:
    return str(v).strip().lower() in ("yes", "y", "true", "1", "met")


def load(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [{k.strip().lower(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def ticket_stats(rows: list[dict]) -> dict:
    opened = [r for r in rows if when(r.get("opened"))]
    closed = [r for r in opened if when(r.get("closed"))]
    hours = [(when(r["closed"]) - when(r["opened"])).total_seconds() / 3600 for r in closed]
    by_month = Counter(when(r["opened"]).strftime("%Y-%m") for r in opened)
    sla = [r for r in opened if r.get("sla_met")]
    words = Counter(w for r in opened for w in re.findall(r"[a-z]{4,}", (r.get("summary") or "").lower()) if w not in STOP)
    p1 = [r for r in opened if str(r.get("priority")).strip().lower() in ("1", "p1", "critical")]
    weekend = [r for r in opened if when(r["opened"]).weekday() >= 4]
    return {
        "total": len(opened), "closed": len(closed), "open": len(opened) - len(closed),
        "sla_pct": round(100 * sum(yes(r["sla_met"]) for r in sla) / len(sla), 1) if sla else None,
        "median_resolution_h": round(statistics.median(hours), 1) if hours else None,
        "p90_resolution_h": round(sorted(hours)[int(0.9 * (len(hours) - 1))], 1) if hours else None,
        "by_month": dict(sorted(by_month.items())), "by_category": Counter(r.get("category") or "Uncategorised" for r in opened).most_common(8),
        "by_priority": Counter(r.get("priority") or "?" for r in opened).most_common(), "p1": len(p1),
        "fri_sat_sun": len(weekend), "top_words": words.most_common(10),
    }


def device_stats(rows: list[dict], today: date) -> dict:
    age = lambda r: today.year - int(r["purchase_year"]) if (r.get("purchase_year") or "").isdigit() else None  # noqa: E731
    win10 = [r["name"] for r in rows if re.search(r"windows 10", r.get("os", ""), re.I) and r.get("type", "").lower() != "server"]
    old_server = [r["name"] for r in rows if r.get("type", "").lower() == "server" and re.search(r"2008|2012|2016", r.get("os", ""))]
    ageing = [r["name"] for r in rows if (age(r) or 0) >= 5 and r.get("type", "").lower() in ("workstation", "laptop", "server", "desktop")]
    unpatched = [r["name"] for r in rows if (r.get("patches_pending") or "0").isdigit() and int(r["patches_pending"]) > 0]
    missing = [r["name"] for r in rows if (r.get("last_seen_days") or "0").isdigit() and int(r["last_seen_days"]) > 30]
    n = len(rows) or 1
    return {"devices": len(rows), "by_type": Counter(r.get("type", "?").lower() for r in rows).most_common(),
            "windows10": win10, "old_server_os": old_server, "ageing_5y": ageing, "patch_compliance_pct": round(100 * (1 - len(unpatched) / n), 1),
            "unpatched": unpatched, "not_seen_30d": missing}


def recommendations(t: dict, d: dict, today: date) -> list[str]:
    rec = []
    if d["windows10"]:
        state = "is past end of support (14 Oct 2025)" if today >= WIN10_EOS else "reaches end of support on 14 Oct 2025"
        rec.append(f"**Replace or upgrade {len(d['windows10'])} Windows 10 device(s)** - Windows 10 {state}; no security fixes without paid ESU.")
    if d["old_server_os"]:
        rec.append(f"**Plan migration of {len(d['old_server_os'])} server(s) on Windows Server 2016 or older** ({', '.join(d['old_server_os'][:5])}).")
    if d["patch_compliance_pct"] < 90:
        rec.append(f"**Patch compliance is {d['patch_compliance_pct']}%** - target 95%+; chase {len(d['unpatched'])} device(s) and fix reboot windows.")
    if d["ageing_5y"]:
        rec.append(f"**Budget for {len(d['ageing_5y'])} device(s) aged 5+ years** - failure rates and support time climb after year 5.")
    if d["not_seen_30d"]:
        rec.append(f"**{len(d['not_seen_30d'])} device(s) not seen for 30+ days** - lost, retired or offline? Remove or reconnect (licence and security risk).")
    if t["sla_pct"] is not None and t["sla_pct"] < 90:
        rec.append(f"**SLA met on {t['sla_pct']}% of tickets** - review the misses: staffing, triage, or unrealistic SLA for this client?")
    if t["by_category"] and t["total"] and t["by_category"][0][1] / t["total"] >= 0.25:
        cat, n = t["by_category"][0]
        rec.append(f"**{cat} is {round(100 * n / t['total'])}% of tickets** - a root-cause fix or training here cuts the most noise.")
    if t["total"] and t["fri_sat_sun"] / t["total"] >= 0.4:
        rec.append(f"**{round(100 * t['fri_sat_sun'] / t['total'])}% of tickets are raised Fri-Sun** - peak trading; consider proactive Friday checks of EPOS/Wi-Fi/payments.")
    return rec or ["No red flags in the data - focus the roadmap on improvements, not fixes."]


def render(client: str, quarter: str, t: dict, d: dict, recs: list[str]) -> str:
    out = [f"# {client} - Quarterly Business Review ({quarter})", "", "## At a glance",
           "| Metric | Value |", "|---|---|",
           f"| Tickets raised | {t['total']} ({t['open']} still open) |",
           f"| SLA met | {'n/a' if t['sla_pct'] is None else str(t['sla_pct']) + '%'} |",
           f"| Median time to resolve | {t['median_resolution_h'] if t['median_resolution_h'] is not None else 'n/a'} h (90% within {t['p90_resolution_h']} h) |",
           f"| Priority 1 incidents | {t['p1']} |",
           f"| Devices managed | {d['devices']} |", f"| Patch compliance | {d['patch_compliance_pct']}% |",
           f"| Windows 10 devices | {len(d['windows10'])} |", "",
           "## Tickets by month", "| Month | Tickets |", "|---|---|", *[f"| {m} | {n} |" for m, n in t["by_month"].items()], "",
           "## What the tickets were about", *[f"- {c}: {n}" for c, n in t["by_category"]],
           "", "Recurring words in summaries: " + ", ".join(f"{w} ({n})" for w, n in t["top_words"][:8]), "",
           "## Estate health", f"- By type: {', '.join(f'{k} {v}' for k, v in d['by_type'])}",
           f"- Aged 5+ years: {len(d['ageing_5y'])}", f"- Not seen in 30+ days: {len(d['not_seen_30d'])}", "",
           "## Recommendations", *[f"{i + 1}. {r}" for i, r in enumerate(recs)], "",
           "## Roadmap for next quarter", "_(engineer to complete: projects, budget ranges, owners)_"]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", required=True)
    ap.add_argument("--quarter", default="")
    ap.add_argument("--tickets", required=True)
    ap.add_argument("--devices", required=True)
    ap.add_argument("--today", default="")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else date.today()
    t, d = ticket_stats(load(a.tickets)), device_stats(load(a.devices), today)
    q = a.quarter or f"{today.year}-Q{(today.month - 1) // 3 + 1}"
    sys.stdout.write(render(a.client, q, t, d, recommendations(t, d, today)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

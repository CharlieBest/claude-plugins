#!/usr/bin/env python3
"""incident.py: a tiny incident log with a timeline, response metrics and status-page drafts.

Incidents live in .incidents/<ID>/ (incident.json + timeline.jsonl), so they can be committed or attached
to a ticket. Standard library only. Times are ISO 8601; "HH:MM" means today in local time.

    incident.py severity --users all --revenue yes --workaround no --data-risk no
    incident.py start "Checkout failing" --severity SEV1 --services checkout,payments --commander Charlie [--impact-start 09:12]
    incident.py log INC-... detected "Pingdom alert: /checkout 500s" [--at 09:14]
    incident.py status INC-...            # state, elapsed, next update due
    incident.py timeline INC-... [--json] # sorted timeline + TTD/TTA/TTM/TTR
    incident.py statuspage INC-... investigating|identified|monitoring|resolved
    incident.py list
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

SEVERITIES = ("SEV1", "SEV2", "SEV3", "SEV4")
CADENCE_MIN = {"SEV1": 30, "SEV2": 60, "SEV3": 240, "SEV4": None}
EVENT_TYPES = ("impact_start", "detected", "declared", "acknowledged", "update", "action", "decision", "note",
               "escalated", "severity", "identified", "mitigated", "monitoring", "resolved", "statuspage")
STATE_AFTER = {"declared": "investigating", "acknowledged": "investigating", "identified": "identified",
               "mitigated": "mitigated", "monitoring": "monitoring", "resolved": "resolved"}
PHASES = ("investigating", "identified", "monitoring", "resolved")


class IncidentError(ValueError):
    pass


def now() -> datetime:
    fixed = os.environ.get("INCIDENT_NOW")  # for tests and replaying
    return datetime.fromisoformat(fixed) if fixed else datetime.now().astimezone().replace(microsecond=0)


def parse_time(s: str | None) -> datetime:
    if not s:
        return now()
    s = s.strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", s)
    if m:
        t = now().replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0)
        return t if t <= now() + timedelta(minutes=5) else t - timedelta(days=1)  # "23:50" logged after midnight
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError as e:
        raise IncidentError(f"can't read time {s!r}: use HH:MM or ISO 8601") from e
    return t if t.tzinfo else t.astimezone()


def fmt_dur(td: timedelta | None) -> str:
    if td is None:
        return "-"
    mins = int(td.total_seconds() // 60)
    if mins < 0:
        return f"-{fmt_dur(-td)}"
    h, m = divmod(mins, 60)
    d, h = divmod(h, 24)
    return f"{d}d {h}h {m}m" if d else f"{h}h {m}m" if h else f"{m}m"


# ------------------------------------------------------------------ severity
def severity(users: str, revenue: bool, workaround: bool, data_risk: bool, safety: bool = False) -> tuple[str, str]:
    """users: all | many | some | few | internal"""
    users = users.lower()
    if users not in ("all", "many", "some", "few", "internal"):
        raise IncidentError("--users must be all, many, some, few or internal")
    if safety or data_risk and users in ("all", "many"):
        return "SEV1", "possible safety issue or data exposure at scale"
    if users == "all" and not workaround:
        return "SEV1", "everyone affected, no workaround"
    if data_risk or (users in ("all", "many") and (revenue or not workaround)):
        return "SEV2", "data at risk, or many users affected with revenue impact or no workaround"
    if users in ("all", "many") or (users == "some" and (revenue or not workaround)):
        return "SEV3", "a real but contained impact"
    return "SEV4", "minor, internal-only or cosmetic"


# ------------------------------------------------------------------ storage
class Store:
    def __init__(self, base: Path):
        self.base = base

    def path(self, iid: str) -> Path:
        p = self.base / iid
        if not (p / "incident.json").exists():
            matches = sorted(d.name for d in self.base.glob(f"*{iid}*") if (d / "incident.json").exists()) if self.base.exists() else []
            if len(matches) == 1:
                return self.base / matches[0]
            raise IncidentError(f"no incident {iid!r}" + (f"; did you mean {', '.join(matches)}?" if matches else ""))
        return p

    def create(self, title: str, sev: str, services: list[str], commander: str, impact_start: datetime | None) -> dict:
        t = now()
        base_id = f"INC-{t:%Y%m%d-%H%M}"
        iid, n = base_id, 1
        while (self.base / iid).exists():
            n += 1
            iid = f"{base_id}-{n}"
        d = self.base / iid
        d.mkdir(parents=True)
        inc = {"id": iid, "title": title, "severity": sev, "services": services, "commander": commander,
               "created": t.isoformat(), "state": "investigating"}
        (d / "incident.json").write_text(json.dumps(inc, indent=2) + "\n")
        if impact_start:
            self.log(iid, "impact_start", "Customer impact began", impact_start)
        self.log(iid, "declared", f"{sev} declared by {commander or 'incident commander'}: {title}", t)
        return inc

    def load(self, iid: str) -> tuple[dict, list[dict]]:
        d = self.path(iid)
        inc = json.loads((d / "incident.json").read_text())
        events = [json.loads(line) for line in (d / "timeline.jsonl").read_text().splitlines() if line.strip()] \
            if (d / "timeline.jsonl").exists() else []
        events.sort(key=lambda e: e["at"])
        return inc, events

    def log(self, iid: str, etype: str, text: str, at: datetime | None = None, by: str = "") -> dict:
        if etype not in EVENT_TYPES:
            raise IncidentError(f"unknown event type {etype!r}; use one of {', '.join(EVENT_TYPES)}")
        d = self.path(iid)
        inc = json.loads((d / "incident.json").read_text())
        if inc["state"] == "resolved" and etype not in ("note", "action", "decision", "resolved"):
            raise IncidentError(f"{inc['id']} is resolved; log a note, or start a new incident if it has recurred")
        ev = {"at": (at or now()).isoformat(), "type": etype, "text": text}
        if by:
            ev["by"] = by
        with (d / "timeline.jsonl").open("a") as f:
            f.write(json.dumps(ev) + "\n")
        if etype in STATE_AFTER:
            inc["state"] = STATE_AFTER[etype]
        if etype == "severity":
            m = re.search(r"SEV[1-4]", text.upper())
            if not m:
                raise IncidentError("a severity event needs the new level, e.g. 'SEV1: now affecting all sites'")
            inc["severity"] = m.group(0)
        (d / "incident.json").write_text(json.dumps(inc, indent=2) + "\n")
        return ev

    def all(self) -> list[dict]:
        if not self.base.exists():
            return []
        return [json.loads((d / "incident.json").read_text()) for d in sorted(self.base.iterdir()) if (d / "incident.json").exists()]


# ------------------------------------------------------------------ analysis
def first(events, *types) -> datetime | None:
    for e in events:
        if e["type"] in types:
            return datetime.fromisoformat(e["at"])
    return None


def metrics(events: list[dict]) -> dict:
    start = first(events, "impact_start")
    det = first(events, "detected") or first(events, "declared")
    ack = first(events, "acknowledged", "declared")
    mit = first(events, "mitigated")
    res = first(events, "resolved")

    def d(a, b):
        return (b - a) if a and b else None
    return {
        "time_to_detect": d(start, det), "time_to_acknowledge": d(det, ack),
        "time_to_mitigate": d(start or det, mit), "time_to_resolve": d(start or det, res),
        "customer_impact": d(start or det, mit or res),
    }


def status(inc: dict, events: list[dict]) -> dict:
    t = now()
    began = first(events, "impact_start") or first(events, "declared")
    comms = [datetime.fromisoformat(e["at"]) for e in events if e["type"] in ("statuspage", "declared")]
    last_comms = max(comms) if comms else None
    cadence = CADENCE_MIN.get(inc["severity"])
    due = (last_comms + timedelta(minutes=cadence)) if (cadence and last_comms and inc["state"] != "resolved") else None
    last = events[-1] if events else None
    return {"id": inc["id"], "title": inc["title"], "severity": inc["severity"], "state": inc["state"],
            "elapsed": fmt_dur(t - began) if began else "-", "last_event": last,
            "next_update_due": due.isoformat() if due else None,
            "update_overdue": bool(due and t > due), "minutes_until_update": int((due - t).total_seconds() // 60) if due else None}


def timeline_md(inc: dict, events: list[dict]) -> str:
    m = metrics(events)
    lines = [f"# {inc['id']}: {inc['title']}", "",
             f"**Severity:** {inc['severity']} | **State:** {inc['state']} | **Services:** {', '.join(inc['services']) or '-'} | **Commander:** {inc['commander'] or '-'}", "",
             "| Time | Event | Detail |", "|---|---|---|"]
    day = None
    for e in events:
        t = datetime.fromisoformat(e["at"])
        stamp = f"{t:%H:%M}" if t.date() == day else f"{t:%Y-%m-%d %H:%M}"
        day = t.date()
        detail = e["text"].replace("|", "\\|") + (f" ({e['by']})" if e.get("by") else "")
        lines.append(f"| {stamp} | {e['type'].replace('_', ' ')} | {detail} |")
    lines += ["", "| Metric | Value |", "|---|---|"]
    names = {"time_to_detect": "Time to detect (impact → detected)", "time_to_acknowledge": "Time to acknowledge",
             "time_to_mitigate": "Time to mitigate", "time_to_resolve": "Time to resolve", "customer_impact": "Customer impact duration"}
    lines += [f"| {names[k]} | {fmt_dur(v)} |" for k, v in m.items()]
    if not first(events, "impact_start"):
        lines += ["", "_No impact_start logged: detection time can't be measured. Add it with `log <id> impact_start ... --at HH:MM`._"]
    return "\n".join(lines)


def statuspage(inc: dict, events: list[dict], phase: str) -> str:
    """A factual skeleton for a public update. Claude fills in the [brackets] in plain language."""
    if phase not in PHASES:
        raise IncidentError(f"phase must be one of {', '.join(PHASES)}")
    services = ", ".join(inc["services"]) or "[affected service]"
    t = now()
    cadence = CADENCE_MIN.get(inc["severity"]) or 60
    nxt = (t + timedelta(minutes=cadence)).strftime("%H:%M %Z").strip()
    head = {"investigating": "Investigating", "identified": "Identified", "monitoring": "Monitoring", "resolved": "Resolved"}[phase]
    body = {
        "investigating": f"We're investigating reports that {services} [is/are unavailable / slower than usual / showing errors] "
                         f"for [some/all] customers since {fmt_time(first(events, 'impact_start', 'detected', 'declared'))}. "
                         f"[What customers can do meanwhile, if anything.] Next update by {nxt}.",
        "identified": f"We've found the cause of the problem affecting {services}: [plain-language cause, no blame, no internal names]. "
                      f"We're [the fix being applied]. Next update by {nxt}.",
        "monitoring": f"A fix has been applied and {services} [is/are] working again. We're monitoring to make sure it stays stable. "
                      f"[Anything customers need to do, e.g. retry failed orders.] Next update by {nxt}.",
        "resolved": f"This incident is resolved. {services} [has/have] been working normally since "
                    f"{fmt_time(first(events, 'mitigated', 'resolved') or t)}. "
                    f"Between {fmt_time(first(events, 'impact_start', 'detected', 'declared'))} and "
                    f"{fmt_time(first(events, 'mitigated', 'resolved') or t)}, [what customers experienced]. "
                    f"[One line on the cause and what we're doing to stop it recurring.] We're sorry for the disruption.",
    }[phase]
    return f"**{head}** - {inc['title']}\n\n{body}"


def fmt_time(t: datetime | None) -> str:
    return t.strftime("%H:%M %Z").strip() if t else "[time]"


# ------------------------------------------------------------------ CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Incident log, metrics and status-page drafts")
    ap.add_argument("--dir", default=os.environ.get("INCIDENT_DIR", ".incidents"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("severity")
    s.add_argument("--users", required=True, help="all | many | some | few | internal")
    for flag in ("revenue", "workaround", "data-risk", "safety"):
        s.add_argument(f"--{flag}", choices=["yes", "no"], default="no")
    st = sub.add_parser("start")
    st.add_argument("title")
    st.add_argument("--severity", required=True, type=str.upper, choices=SEVERITIES)
    st.add_argument("--services", default="")
    st.add_argument("--commander", default="")
    st.add_argument("--impact-start")
    lg = sub.add_parser("log")
    lg.add_argument("id")
    lg.add_argument("type", choices=EVENT_TYPES)
    lg.add_argument("text")
    lg.add_argument("--at")
    lg.add_argument("--by", default="")
    for name in ("status", "timeline"):
        p = sub.add_parser(name)
        p.add_argument("id")
        p.add_argument("--json", action="store_true")
    sp = sub.add_parser("statuspage")
    sp.add_argument("id")
    sp.add_argument("phase", choices=PHASES)
    sub.add_parser("list")
    a = ap.parse_args(argv)
    store = Store(Path(a.dir))
    try:
        if a.cmd == "severity":
            level, why = severity(a.users, a.revenue == "yes", a.workaround == "yes", a.data_risk == "yes", a.safety == "yes")
            cad = CADENCE_MIN[level]
            print(f"{level}: {why}. Status updates {'every ' + str(cad) + ' min' if cad else 'not required'}.")
        elif a.cmd == "start":
            inc = store.create(a.title, a.severity, [x.strip() for x in a.services.split(",") if x.strip()], a.commander,
                               parse_time(a.impact_start) if a.impact_start else None)
            print(f"{inc['id']} opened ({inc['severity']}). Log events with: incident.py log {inc['id']} <type> \"...\"")
        elif a.cmd == "log":
            ev = store.log(a.id, a.type, a.text, parse_time(a.at), a.by)
            inc, _ = store.load(a.id)
            print(f"{inc['id']} {datetime.fromisoformat(ev['at']):%H:%M} {a.type}: {a.text}  [state: {inc['state']}]")
        elif a.cmd == "status":
            inc, events = store.load(a.id)
            s_ = status(inc, events)
            if a.json:
                print(json.dumps(s_, indent=2))
            else:
                due = "" if not s_["next_update_due"] else (
                    f" | update OVERDUE by {-s_['minutes_until_update']}m" if s_["update_overdue"] else f" | next update in {s_['minutes_until_update']}m")
                print(f"{s_['id']} {s_['severity']} {s_['state']} | elapsed {s_['elapsed']}{due}\n{s_['title']}")
        elif a.cmd == "timeline":
            inc, events = store.load(a.id)
            if a.json:
                print(json.dumps({"incident": inc, "events": events,
                                  "metrics": {k: (v.total_seconds() / 60 if v else None) for k, v in metrics(events).items()}}, indent=2))
            else:
                print(timeline_md(inc, events))
        elif a.cmd == "statuspage":
            inc, events = store.load(a.id)
            print(statuspage(inc, events, a.phase))
        elif a.cmd == "list":
            for inc in store.all():
                print(f"{inc['id']}  {inc['severity']}  {inc['state']:<13} {inc['title']}")
    except IncidentError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

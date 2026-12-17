"""incident-commander: severity matrix, log/state machine, metrics, cadence and status-page drafts."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("incident", ROOT / "plugins/incident-commander/scripts/incident.py")
inc = importlib.util.module_from_spec(spec)
sys.modules["incident"] = inc
spec.loader.exec_module(inc)


@pytest.mark.parametrize("users,rev,wa,data,expected", [
    ("all", True, False, False, "SEV1"),
    ("many", False, False, True, "SEV1"),
    ("some", False, True, True, "SEV2"),
    ("many", True, True, False, "SEV2"),
    ("many", False, True, False, "SEV3"),
    ("some", True, True, False, "SEV3"),
    ("few", False, True, False, "SEV4"),
    ("internal", False, False, False, "SEV4"),
])
def test_severity(users, rev, wa, data, expected):
    assert inc.severity(users, rev, wa, data)[0] == expected


def at(monkeypatch, t):
    monkeypatch.setenv("INCIDENT_NOW", f"2026-12-17T{t}:00+00:00")


def test_lifecycle_metrics_and_cadence(tmp_path, monkeypatch, capsys):
    d = ["--dir", str(tmp_path)]
    at(monkeypatch, "09:20")
    assert inc.main(d + ["start", "Checkout down", "--severity", "sev1", "--services", "checkout", "--commander", "Sam", "--impact-start", "09:05"]) == 0
    iid = capsys.readouterr().out.split()[0]
    assert inc.main(d + ["log", iid, "detected", "Alert fired", "--at", "09:12"]) == 0
    at(monkeypatch, "09:40")
    inc.main(d + ["log", iid, "identified", "Bad config push"])
    at(monkeypatch, "09:55")
    inc.main(d + ["log", iid, "mitigated", "Rolled back"])
    store = inc.Store(tmp_path)
    i, events = store.load(iid)
    assert i["state"] == "mitigated" and [e["type"] for e in events][:3] == ["impact_start", "detected", "declared"]
    m = inc.metrics(events)
    assert inc.fmt_dur(m["time_to_detect"]) == "7m"
    assert inc.fmt_dur(m["time_to_mitigate"]) == "50m"
    # SEV1: update every 30 min from the last comms (declared at 09:20) -> due 09:50, so overdue at 09:55
    s = inc.status(i, events)
    assert s["update_overdue"] and s["minutes_until_update"] == -5
    inc.main(d + ["log", iid, "statuspage", "Monitoring update posted"])
    s = inc.status(*store.load(iid))
    assert not s["update_overdue"] and s["minutes_until_update"] == 30
    at(monkeypatch, "10:30")
    inc.main(d + ["log", iid, "resolved", "Stable for 30 min"])
    s = inc.status(*store.load(iid))
    assert s["state"] == "resolved" and s["next_update_due"] is None
    md = inc.timeline_md(*store.load(iid))
    assert "| Time to resolve | 1h 25m |" in md and "Rolled back" in md


def test_severity_change_and_rules(tmp_path, monkeypatch, capsys):
    at(monkeypatch, "12:00")
    store = inc.Store(tmp_path)
    i = store.create("Wi-Fi slow", "SEV3", [], "", None)
    store.log(i["id"], "severity", "SEV2: now three venues")
    assert store.load(i["id"])[0]["severity"] == "SEV2"
    with pytest.raises(inc.IncidentError):
        store.log(i["id"], "severity", "worse now")
    with pytest.raises(inc.IncidentError):
        store.log(i["id"], "explode", "x")
    store.log(i["id"], "resolved", "fixed")
    with pytest.raises(inc.IncidentError, match="resolved"):
        store.log(i["id"], "identified", "late")
    store.log(i["id"], "note", "vendor RCA received")  # notes still allowed
    # partial ID lookup
    assert store.path(i["id"][-4:]).name == i["id"]


def test_statuspage_and_time_parsing(tmp_path, monkeypatch):
    at(monkeypatch, "00:10")
    # "23:50" logged just after midnight means yesterday
    assert inc.parse_time("23:50").day == 16
    with pytest.raises(inc.IncidentError):
        inc.parse_time("ten past")
    store = inc.Store(tmp_path)
    i = store.create("Bookings down", "SEV2", ["online bookings"], "Sam", inc.parse_time("23:50"))
    text = inc.statuspage(*store.load(i["id"]), "investigating")
    assert text.startswith("**Investigating**") and "online bookings" in text and "since 23:50" in text and "Next update by 01:10" in text
    with pytest.raises(inc.IncidentError):
        inc.statuspage(*store.load(i["id"]), "panicking")


def test_timeline_json(tmp_path, monkeypatch, capsys):
    at(monkeypatch, "08:00")
    store = inc.Store(tmp_path)
    i = store.create("x", "SEV4", [], "", None)
    capsys.readouterr()
    assert inc.main(["--dir", str(tmp_path), "timeline", i["id"], "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["incident"]["id"] == i["id"] and data["metrics"]["time_to_resolve"] is None

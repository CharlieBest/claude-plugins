#!/usr/bin/env python3
"""scorecard.py: score mock interviews against fixed rubrics and track progress over time.

    scorecard.py rubrics                                   # list rubrics
    scorecard.py rubric fde [--json]                       # show one rubric
    scorecard.py score --rubric fde --scores '{"discovery": 3, ...}' [--evidence '{"discovery": "..."}']
                       [--question "..."] [--level senior] [--save] [--json]
    scorecard.py history [--rubric fde] [--json]           # trends per dimension and what to practise next

History is kept in ~/.interview-prep/history.jsonl (override with INTERVIEW_PREP_HOME). Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

RUBRICS = Path(__file__).resolve().parents[1] / "skills/interview-prep/rubrics"
VERDICTS = [(3.5, "Strong hire"), (3.0, "Hire"), (2.5, "Leaning no hire"), (0.0, "No hire")]


class ScoreError(ValueError):
    pass


def home() -> Path:
    return Path(os.environ.get("INTERVIEW_PREP_HOME") or Path.home() / ".interview-prep")


def rubric_names() -> list[str]:
    return sorted(p.stem for p in RUBRICS.glob("*.json"))


def load_rubric(name: str) -> dict:
    p = RUBRICS / f"{name}.json"
    if not p.exists():
        raise ScoreError(f"unknown rubric {name!r}; choose from {', '.join(rubric_names())}")
    return json.loads(p.read_text())


def score(rubric: dict, scores: dict, evidence: dict | None = None) -> dict:
    dims = {d["id"]: d for d in rubric["dimensions"]}
    missing = [d for d in dims if d not in scores]
    unknown = [d for d in scores if d not in dims]
    if missing or unknown:
        raise ScoreError("scores must cover exactly: " + ", ".join(dims)
                         + (f" (missing {', '.join(missing)})" if missing else "") + (f" (unknown {', '.join(unknown)})" if unknown else ""))
    for k, v in scores.items():
        if not isinstance(v, (int, float)) or not 1 <= v <= 4 or (v * 2) != int(v * 2):
            raise ScoreError(f"{k}: score must be 1-4 in steps of 0.5, got {v!r}")
    total_w = sum(d["weight"] for d in dims.values())
    weighted = sum(scores[k] * dims[k]["weight"] for k in dims) / total_w
    verdict = next(label for cut, label in VERDICTS if weighted >= cut)
    red_flags = [k for k, v in scores.items() if v <= 1]
    if red_flags and verdict in ("Strong hire", "Hire"):
        verdict = "Leaning no hire"  # one clear miss on a core dimension usually sinks a loop
    order = sorted(dims, key=lambda k: (scores[k], -dims[k]["weight"]))
    focus = []
    for k in order[:2]:
        if scores[k] >= 4:
            continue
        nxt = str(min(4, int(scores[k]) + 1))
        focus.append({"id": k, "name": dims[k]["name"], "score": scores[k],
                      "now": dims[k]["levels"][str(int(scores[k]))], "next_level": dims[k]["levels"][nxt]})
    return {"rubric": rubric["name"], "weighted": round(weighted, 2), "percent": round((weighted - 1) / 3 * 100),
            "verdict": verdict, "red_flags": red_flags, "scores": scores, "evidence": evidence or {}, "focus": focus}


def save(result: dict, question: str, level: str) -> None:
    h = home()
    h.mkdir(parents=True, exist_ok=True)
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "question": question, "level": level, **result}
    with (h / "history.jsonl").open("a") as f:
        f.write(json.dumps(rec) + "\n")


def history(rubric: str | None = None) -> dict:
    path = home() / "history.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    if rubric:
        rows = [r for r in rows if r["rubric"] == rubric]
    out: dict = {"sessions": len(rows), "by_rubric": {}}
    for name in sorted({r["rubric"] for r in rows}):
        rs = [r for r in rows if r["rubric"] == name]
        dims = load_rubric(name)["dimensions"] if (RUBRICS / f"{name}.json").exists() else []
        recent, earlier = rs[-3:], rs[:-3] or rs[:1]
        trend = {}
        for d in dims:
            r_avg = sum(x["scores"][d["id"]] for x in recent) / len(recent)
            e_avg = sum(x["scores"][d["id"]] for x in earlier) / len(earlier)
            delta = r_avg - e_avg if len(rs) > 1 else 0.0
            trend[d["id"]] = {"name": d["name"], "recent": round(r_avg, 2), "change": round(delta, 2),
                              "arrow": "↑" if delta >= 0.25 else "↓" if delta <= -0.25 else "→"}
        weakest = sorted(trend.items(), key=lambda kv: kv[1]["recent"])[:2]
        out["by_rubric"][name] = {
            "sessions": len(rs),
            "latest": {"weighted": rs[-1]["weighted"], "verdict": rs[-1]["verdict"], "ts": rs[-1]["ts"]},
            "first_weighted": rs[0]["weighted"], "dimensions": trend,
            "practise_next": [{"id": k, "name": v["name"], "recent": v["recent"]} for k, v in weakest if v["recent"] < 3.5],
        }
    return out


def print_rubric(r: dict) -> None:
    print(f"# {r['title']} ({r['name']})\nScale: " + ", ".join(f"{k} = {v}" for k, v in r["scale"].items()) + "\n")
    for d in r["dimensions"]:
        print(f"## {d['name']} [{d['id']}] weight {d['weight']}")
        for lvl, desc in d["levels"].items():
            print(f"  {lvl}: {desc}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Mock interview scorecards and progress")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("rubrics")
    r = sub.add_parser("rubric")
    r.add_argument("name")
    r.add_argument("--json", action="store_true")
    s = sub.add_parser("score")
    s.add_argument("--rubric", required=True)
    s.add_argument("--scores", required=True, help='JSON, e.g. {"discovery": 3}')
    s.add_argument("--evidence", default="{}", help="JSON of dimension -> what the candidate said or did")
    s.add_argument("--question", default="")
    s.add_argument("--level", default="")
    s.add_argument("--save", action="store_true")
    s.add_argument("--json", action="store_true")
    h = sub.add_parser("history")
    h.add_argument("--rubric")
    h.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "rubrics":
            for n in rubric_names():
                print(f"{n:<14} {load_rubric(n)['title']}")
        elif a.cmd == "rubric":
            rb = load_rubric(a.name)
            print(json.dumps(rb, indent=2)) if a.json else print_rubric(rb)
        elif a.cmd == "score":
            try:
                scores, evidence = json.loads(a.scores), json.loads(a.evidence)
            except json.JSONDecodeError as e:
                raise ScoreError(f"--scores/--evidence must be JSON: {e}") from e
            res = score(load_rubric(a.rubric), scores, evidence)
            if a.save:
                save(res, a.question, a.level)
            if a.json:
                print(json.dumps(res, indent=2))
            else:
                print(f"{res['verdict']}: {res['weighted']}/4 ({res['percent']}%)" + (" [saved]" if a.save else ""))
                if res["red_flags"]:
                    print("Red flags (scored 1): " + ", ".join(res["red_flags"]))
                for f in res["focus"]:
                    print(f"- Work on {f['name']} ({f['score']}): to reach the next level, {f['next_level'][0].lower() + f['next_level'][1:]}")
        elif a.cmd == "history":
            hist = history(a.rubric)
            if a.json:
                print(json.dumps(hist, indent=2))
            elif not hist["sessions"]:
                print("No saved sessions yet. Run a mock interview and score it with --save.")
            else:
                for name, info in hist["by_rubric"].items():
                    print(f"## {name}: {info['sessions']} sessions, {info['first_weighted']} → {info['latest']['weighted']} ({info['latest']['verdict']})")
                    for d in info["dimensions"].values():
                        print(f"  {d['arrow']} {d['name']:<38} {d['recent']:.2f} ({d['change']:+.2f})")
                    if info["practise_next"]:
                        print("  Practise next: " + ", ".join(p["name"] for p in info["practise_next"]))
    except ScoreError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

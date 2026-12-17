#!/usr/bin/env python3
"""Weighted AI readiness score with tiers, weak spots, fixes and red flags."""

from __future__ import annotations

import json
import sys

WEIGHTS = {"strategy": 0.20, "data": 0.20, "process": 0.15, "people": 0.15, "technology": 0.15, "governance": 0.15}
FIXES = {
    "strategy": "Agree one business problem and owner; define a 6-month success metric before buying anything.",
    "data": "Map where the data lives, get an export, and fix the top data-quality issue for the pilot process.",
    "process": "Write the process down step by step (a 1-page SOP) - AI can't automate what isn't defined.",
    "people": "Name a champion, run a 1-hour hands-on session, and be clear AI is there to remove drudgery.",
    "technology": "Confirm APIs/exports for the systems involved; start with tools already licensed (M365 Copilot, Google Gemini).",
    "governance": "Write a 1-page AI use policy, decide what data may go into AI tools, and do a DPIA if personal data is involved.",
}


def score(answers: dict) -> dict:
    dims = answers.get("scores", {})
    known = {k: float(v) for k, v in dims.items() if k in WEIGHTS and v is not None}
    for k, v in known.items():
        if not 1 <= v <= 5:
            raise ValueError(f"{k} must be 1-5")
    if not known:
        raise ValueError("no scores")
    wsum = sum(WEIGHTS[k] for k in known)
    pct = round(sum((known[k] - 1) / 4 * WEIGHTS[k] for k in known) / wsum * 100)
    tier = "Ready to scale" if pct >= 70 and min(known.values()) >= 3 else "Ready to pilot" if pct >= 45 else "Exploring"
    weak = sorted(known, key=lambda k: (known[k], -WEIGHTS[k]))[:3]
    flags = []
    if answers.get("personal_data") and known.get("governance", 0) <= 2:
        flags.append("Personal data with weak governance: a DPIA is required before any pilot (UK GDPR Art. 35 for high-risk processing).")
    if answers.get("customer_facing") and known.get("governance", 0) <= 3:
        flags.append("Customer-facing AI: add human review, a way to reach a person, and clear disclosure that it's AI.")
    if known.get("data", 5) <= 2 and tier != "Exploring":
        tier = "Exploring"
        flags.append("Data is the blocker: fix data access/quality first - downgraded to Exploring.")
    return {"score_pct": pct, "tier": tier, "dimensions": {k: known.get(k, "unknown") for k in WEIGHTS},
            "weakest": [{"dimension": k, "score": known[k], "fix": FIXES[k]} for k in weak if known[k] < 4], "red_flags": flags,
            "next_step": {"Exploring": "Paid discovery + roadmap (1-2 weeks) - no build yet.",
                          "Ready to pilot": "One tightly scoped pilot (4-6 weeks) with a success metric agreed up front.",
                          "Ready to scale": "Roll out the proven use case; add monitoring, evals and an internal owner."}[tier]}


if __name__ == "__main__":
    print(json.dumps(score(json.load(open(sys.argv[1]))), indent=1))

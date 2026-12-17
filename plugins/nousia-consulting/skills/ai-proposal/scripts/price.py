#!/usr/bin/env python3
"""Proposal pricing: phases x day rate, contingency, VAT, milestones + sanity checks."""

from __future__ import annotations

import json
import sys


def price(phases: dict, rates: dict) -> dict:
    rate = float(rates["day_rate"])
    cont = float(rates.get("contingency_pct", 10)) / 100
    vat = float(rates.get("vat_pct", 20)) / 100 if rates.get("vat_registered", True) else 0.0
    rows, warnings = [], []
    for p in phases["phases"]:
        days = float(p["days"])
        fee = days * float(p.get("day_rate", rate)) + float(p.get("fixed_costs", 0))
        rows.append({"phase": p["name"], "days": days, "fee": round(fee, 2), "deliverables": p.get("deliverables", []), "monthly": bool(p.get("monthly"))})
    project = [r for r in rows if not r["monthly"]]
    subtotal = sum(r["fee"] for r in project)
    contingency = round(subtotal * cont, 2)
    net = subtotal + contingency
    names = " ".join(p["name"].lower() for p in phases["phases"])
    deliv = " ".join(d.lower() for p in phases["phases"] for d in p.get("deliverables", []))
    if "eval" not in deliv and "test" not in deliv:
        warnings.append("No evaluation/testing deliverable - add evals so 'done' is measurable.")
    if "handover" not in deliv and "training" not in deliv and "document" not in deliv:
        warnings.append("No handover/training/documentation - the client can't own it after you leave.")
    if phases.get("personal_data") and "dpia" not in deliv:
        warnings.append("Personal data involved but no DPIA deliverable.")
    if "discovery" not in names and phases.get("tier") == "Exploring":
        warnings.append("Client is 'Exploring' - start with a paid discovery phase.")
    split = rates.get("milestones", [40, 40, 20])
    return {"currency": rates.get("currency", "GBP"), "day_rate": rate, "phases": rows, "subtotal": round(subtotal, 2),
            "contingency": contingency, "net": round(net, 2), "vat": round(net * vat, 2), "total": round(net * (1 + vat), 2),
            "monthly": [{"phase": r["phase"], "per_month_net": r["fee"]} for r in rows if r["monthly"]],
            "milestones": [{"pct": s, "amount_net": round(net * s / 100, 2)} for s in split], "warnings": warnings}


if __name__ == "__main__":
    print(json.dumps(price(json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))), indent=1))

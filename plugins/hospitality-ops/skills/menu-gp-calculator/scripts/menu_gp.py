#!/usr/bin/env python3
"""Recipe costing, GP% (UK, ex-VAT), target pricing and menu engineering."""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys

UNITS = {"g": ("g", 1), "kg": ("g", 1000), "ml": ("ml", 1), "l": ("ml", 1000), "cl": ("ml", 10), "each": ("each", 1), "ea": ("each", 1)}


def base(qty: float, unit: str) -> tuple[float, str]:
    u = unit.strip().lower()
    if u not in UNITS:
        raise ValueError(f"unknown unit {unit!r} (use g, kg, ml, l, cl, each)")
    kind, mult = UNITS[u]
    return qty * mult, kind


def read(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [{k.strip().lower(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def unit_costs(rows: list[dict]) -> dict[str, tuple[float, str]]:
    out = {}
    for r in rows:
        size, kind = base(float(r["pack_size"]), r["unit"])
        yld = float(r.get("yield_pct") or 100) / 100
        if not 0 < yld <= 1:
            raise ValueError(f"{r['ingredient']}: yield_pct must be 1-100")
        out[r["ingredient"].lower()] = (float(r["pack_cost"]) / (size * yld), kind)
    return out


def dish_costs(recipes: list[dict], costs: dict) -> tuple[dict[str, float], list[str]]:
    totals: dict[str, float] = {}
    missing = []
    for r in recipes:
        ing = r["ingredient"].lower()
        if ing not in costs:
            missing.append(f"{r['dish']}: no price for {r['ingredient']}")
            continue
        qty, kind = base(float(r["qty"]), r["unit"])
        per, ckind = costs[ing]
        if kind != ckind:
            missing.append(f"{r['dish']}: {r['ingredient']} is priced per {ckind} but the recipe uses {r['unit']}")
            continue
        totals[r["dish"]] = totals.get(r["dish"], 0) + qty * per
    return totals, missing


def round_price(p: float, step: float) -> float:
    if step == 0.95:
        return math.ceil(p - 0.95) + 0.95 if p > 0.95 else 0.95
    return math.ceil(p / step - 1e-9) * step


def analyse(costs: dict[str, float], menu: list[dict], target: float, vat: float, step: float) -> dict:
    rows = []
    for m in menu:
        dish = m["dish"]
        if dish not in costs:
            continue
        price = float(m["price"])
        ex = price / (1 + vat / 100)
        cost = costs[dish]
        gp = (ex - cost) / ex * 100 if ex else 0
        suggested = round_price(cost / (1 - target / 100) * (1 + vat / 100), step)
        rows.append({"dish": dish, "cost": round(cost, 2), "price": price, "price_ex_vat": round(ex, 2), "gp_pct": round(gp, 1),
                     "cash_gp": round(ex - cost, 2), "sold": int(m["sold"]) if (m.get("sold") or "").isdigit() else None,
                     "suggested_price": round(suggested, 2) if gp < target else None})
    sold = [r for r in rows if r["sold"] is not None]
    if sold and len(sold) == len(rows):
        total = sum(r["sold"] for r in rows) or 1
        pop_line = 0.7 / len(rows)
        avg_cash = sum(r["cash_gp"] * r["sold"] for r in rows) / total
        for r in rows:
            popular, profitable = r["sold"] / total >= pop_line, r["cash_gp"] >= avg_cash
            r["class"] = ("Star" if profitable else "Ploughhorse") if popular else ("Puzzle" if profitable else "Dog")
            if r["suggested_price"]:
                r["extra_per_period"] = round((r["suggested_price"] - r["price"]) / (1 + vat / 100) * r["sold"], 2)
        overall = sum(r["cash_gp"] * r["sold"] for r in rows) / sum(r["price_ex_vat"] * r["sold"] for r in rows) * 100
    else:
        overall = sum(r["gp_pct"] for r in rows) / len(rows) if rows else 0
    rows.sort(key=lambda r: r["gp_pct"])
    return {"target_gp": target, "vat": vat, "overall_gp_pct": round(overall, 1), "dishes": rows}


def render(res: dict, missing: list[str]) -> str:
    icon = {"Star": "⭐", "Ploughhorse": "🐴", "Puzzle": "🧩", "Dog": "🐶"}
    lines = [f"# Menu GP - overall {res['overall_gp_pct']}% (target {res['target_gp']}%)", "",
             "| Dish | Cost | Price | GP% | Cash GP | Sold | Class | Suggested |", "|---|---|---|---|---|---|---|---|"]
    for r in res["dishes"]:
        flag = " ⚠" if r["gp_pct"] < res["target_gp"] else ""
        lines.append(f"| {r['dish']} | £{r['cost']:.2f} | £{r['price']:.2f} | {r['gp_pct']}%{flag} | £{r['cash_gp']:.2f} | {r['sold'] or '-'} | "
                     f"{icon.get(r.get('class'), '')} {r.get('class', '')} | {'£%.2f' % r['suggested_price'] if r['suggested_price'] else '-'} |")
    if missing:
        lines += ["", "**Couldn't cost:**", *[f"- {m}" for m in missing]]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ingredients", required=True)
    ap.add_argument("--recipes", required=True)
    ap.add_argument("--menu", required=True)
    ap.add_argument("--target", type=float, default=70)
    ap.add_argument("--vat", type=float, default=20)
    ap.add_argument("--round", type=float, default=0.50)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    costs, missing = dish_costs(read(a.recipes), unit_costs(read(a.ingredients)))
    res = analyse(costs, read(a.menu), a.target, a.vat, a.round)
    print(json.dumps({**res, "missing": missing}, indent=1) if a.json else render(res, missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())

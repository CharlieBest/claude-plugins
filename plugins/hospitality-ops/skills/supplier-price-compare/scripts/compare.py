#!/usr/bin/env python3
"""Normalise supplier quotes to unit prices and find savings. Standard library only.

usage: compare.py quotes.csv [--json]
quotes.csv: product,supplier,pack,price[,current][,usage_per_week]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict

UNITS = {  # -> (base unit, multiplier)
    "kg": ("kg", 1.0), "g": ("kg", 0.001), "gram": ("kg", 0.001), "grams": ("kg", 0.001),
    "l": ("L", 1.0), "lt": ("L", 1.0), "ltr": ("L", 1.0), "litre": ("L", 1.0), "litres": ("L", 1.0), "liter": ("L", 1.0),
    "ml": ("L", 0.001), "cl": ("L", 0.01),
}
PACK_RE = re.compile(r"(?:(\d+)\s*[x×*]\s*)?(\d+(?:\.\d+)?)\s*(kg|g|grams?|l|lt|ltr|litres?|liters?|ml|cl)\b", re.I)
COUNT_RE = re.compile(r"(?:case|pack|box|tray)?\s*(?:of)?\s*(\d+)\s*(?:x)?\s*(?:each|units?|pcs?|pieces?|bottles?|cans?)?$", re.I)


def parse_pack(pack: str) -> tuple[float, str] | None:
    """'12 x 1L' -> (12.0, 'L'); '6x2.5kg' -> (15.0, 'kg'); '24 x 330ml' -> (7.92, 'L'); 'case of 6' -> (6, 'each')."""
    p = pack.strip().lower()
    m = PACK_RE.search(p)
    if m:
        n = int(m.group(1)) if m.group(1) else 1
        unit, mult = UNITS[m.group(3).lower()]
        return round(n * float(m.group(2)) * mult, 6), unit
    if p in ("each", "single", "unit", "1"):
        return 1.0, "each"
    m = COUNT_RE.fullmatch(p)
    if m:
        return float(m.group(1)), "each"
    return None


def money(s: str) -> float:
    return float(re.sub(r"[^\d.]", "", s or "0") or 0)


def compare(rows: list[dict]) -> dict:
    by_product: dict[str, list[dict]] = defaultdict(list)
    unparsed = []
    for r in rows:
        parsed = parse_pack(r.get("pack", ""))
        price = money(r.get("price", ""))
        if not parsed or price <= 0:
            unparsed.append({"product": r.get("product"), "supplier": r.get("supplier"), "pack": r.get("pack"), "price": r.get("price")})
            continue
        qty, unit = parsed
        by_product[r["product"].strip()].append({
            "supplier": r["supplier"].strip(), "pack": r["pack"].strip(), "price": price, "qty": qty, "unit": unit,
            "unit_price": round(price / qty, 4), "current": str(r.get("current", "")).strip().lower() in ("yes", "y", "true", "1"),
            "usage_per_week": money(r.get("usage_per_week", "")),
        })
    result, total_saving = {}, 0.0
    for product, quotes in sorted(by_product.items()):
        units = {q["unit"] for q in quotes}
        if len(units) > 1:
            unparsed.append({"product": product, "problem": f"mixed units {sorted(units)} - can't compare"})
            continue
        quotes.sort(key=lambda q: q["unit_price"])
        best = quotes[0]
        cur = next((q for q in quotes if q["current"]), None)
        entry = {"unit": best["unit"], "cheapest": best["supplier"], "cheapest_unit_price": best["unit_price"], "quotes": quotes}
        if cur and cur is not best:
            pct = (cur["unit_price"] - best["unit_price"]) / cur["unit_price"] * 100
            entry["current"] = cur["supplier"]
            entry["saving_pct"] = round(pct, 1)
            if cur["usage_per_week"]:
                # usage is in the current supplier's packs
                units_per_week = cur["usage_per_week"] * cur["qty"]
                annual = units_per_week * (cur["unit_price"] - best["unit_price"]) * 52
                entry["saving_per_year"] = round(annual, 2)
                total_saving += annual
        result[product] = entry
    return {"products": result, "unparsed": unparsed, "total_saving_per_year": round(total_saving, 2)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    with open(a.csv, newline="", encoding="utf-8-sig") as f:
        res = compare(list(csv.DictReader(f)))
    if a.json:
        print(json.dumps(res, indent=2))
        return 0
    for product, e in res["products"].items():
        print(f"\n{product}  (per {e['unit']})")
        for q in e["quotes"]:
            mark = "★" if q["supplier"] == e["cheapest"] else " "
            cur = " (current)" if q["current"] else ""
            print(f"  {mark} {q['supplier']:<18} £{q['unit_price']:>8.3f}/{e['unit']}   {q['pack']} @ £{q['price']:.2f}{cur}")
        if "saving_pct" in e:
            extra = f", ~£{e['saving_per_year']:,.0f}/year" if "saving_per_year" in e else ""
            print(f"    → switch {e['current']} → {e['cheapest']}: {e['saving_pct']}% cheaper{extra}")
    if res["unparsed"]:
        print("\nCOULD NOT COMPARE (check pack/price):")
        for u in res["unparsed"]:
            print("  -", u)
    if res["total_saving_per_year"]:
        print(f"\nEstimated total saving: £{res['total_saving_per_year']:,.0f}/year")
    return 0


if __name__ == "__main__":
    sys.exit(main())

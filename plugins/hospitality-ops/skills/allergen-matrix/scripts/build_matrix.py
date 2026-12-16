#!/usr/bin/env python3
"""Build a UK 14-allergen matrix from recipes + ingredient specs. Standard library only.

usage: build_matrix.py recipes.csv ingredients.csv --out NAME [--venue NAME]
recipes.csv:      dish,ingredient
ingredients.csv:  ingredient,allergens,may_contain,source   (allergens ';'-separated)
"""
from __future__ import annotations

import argparse
import csv
import html
import sys
from collections import defaultdict
from datetime import date

ALLERGENS = ["Celery", "Gluten", "Crustaceans", "Eggs", "Fish", "Lupin", "Milk", "Molluscs",
             "Mustard", "Tree nuts", "Peanuts", "Sesame", "Soya", "Sulphites"]
ALIASES = {
    "celery": "Celery", "celeriac": "Celery",
    "gluten": "Gluten", "cereals containing gluten": "Gluten", "wheat": "Gluten", "barley": "Gluten", "rye": "Gluten", "oats": "Gluten", "spelt": "Gluten",
    "crustaceans": "Crustaceans", "crustacean": "Crustaceans", "prawn": "Crustaceans", "shellfish": "Crustaceans",
    "egg": "Eggs", "eggs": "Eggs",
    "fish": "Fish",
    "lupin": "Lupin",
    "milk": "Milk", "dairy": "Milk", "lactose": "Milk",
    "molluscs": "Molluscs", "mollusc": "Molluscs", "mussels": "Molluscs", "squid": "Molluscs",
    "mustard": "Mustard",
    "tree nuts": "Tree nuts", "nuts": "Tree nuts", "nut": "Tree nuts", "almond": "Tree nuts", "hazelnut": "Tree nuts", "walnut": "Tree nuts", "cashew": "Tree nuts", "pistachio": "Tree nuts", "pecan": "Tree nuts",
    "peanuts": "Peanuts", "peanut": "Peanuts", "groundnut": "Peanuts",
    "sesame": "Sesame",
    "soya": "Soya", "soy": "Soya", "soybean": "Soya",
    "sulphites": "Sulphites", "sulphur dioxide": "Sulphites", "sulfites": "Sulphites", "so2": "Sulphites",
}


class MatrixError(Exception):
    pass


def norm_allergens(field: str, where: str) -> set[str]:
    out = set()
    for raw in (field or "").replace(",", ";").split(";"):
        a = raw.strip().lower()
        if not a or a in ("none", "-", "n/a"):
            continue
        if a not in ALIASES:
            raise MatrixError(f"unknown allergen '{raw.strip()}' for {where} (use one of the 14: {', '.join(ALLERGENS)})")
        out.add(ALIASES[a])
    return out


def load(recipes_path: str, ingredients_path: str):
    recipes: dict[str, list[str]] = defaultdict(list)
    with open(recipes_path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            recipes[r["dish"].strip()].append(r["ingredient"].strip())
    ingredients = {}
    with open(ingredients_path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            name = r["ingredient"].strip()
            ingredients[name.lower()] = {
                "contains": norm_allergens(r.get("allergens", ""), name),
                "may": norm_allergens(r.get("may_contain", ""), name),
                "source": (r.get("source") or "").strip(),
            }
    return recipes, ingredients


def resolve(dish: str, recipes, ingredients, stack=()):
    """Returns (contains, may_contain, unknown_ingredients, unsourced). Sub-recipes expand recursively."""
    if dish in stack:
        raise MatrixError(f"recipe loop: {' -> '.join(stack + (dish,))}")
    contains, may, unknown, unsourced = set(), set(), set(), set()
    for ing in recipes[dish]:
        if ing in recipes:  # sub-recipe
            c, m, u, s = resolve(ing, recipes, ingredients, stack + (dish,))
            contains |= c
            may |= m
            unknown |= u
            unsourced |= s
        elif ing.lower() in ingredients:
            spec = ingredients[ing.lower()]
            contains |= spec["contains"]
            may |= spec["may"]
            if not spec["source"]:
                unsourced.add(ing)
        else:
            unknown.add(ing)
    return contains, may - contains, unknown, unsourced


def build(recipes, ingredients, menu_only=True):
    used_as_sub = {i for ings in recipes.values() for i in ings if i in recipes}
    dishes = [d for d in recipes if not (menu_only and d in used_as_sub)]
    rows, unknown, unsourced = [], set(), set()
    for d in dishes:
        c, m, u, s = resolve(d, recipes, ingredients)
        unknown |= u
        unsourced |= s
        rows.append({"dish": d, "contains": c, "may": m})
    return rows, sorted(unknown), sorted(unsourced)


def write_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Dish"] + ALLERGENS)
        for r in rows:
            w.writerow([r["dish"]] + ["CONTAINS" if a in r["contains"] else "MAY CONTAIN" if a in r["may"] else "" for a in ALLERGENS])


def write_html(rows, path, venue):
    e = html.escape
    head = "".join(f"<th><span>{e(a)}</span></th>" for a in ALLERGENS)
    body = "".join(
        "<tr><td class='dish'>" + e(r["dish"]) + "</td>" +
        "".join("<td class='c'>●</td>" if a in r["contains"] else "<td class='m'>◐</td>" if a in r["may"] else "<td></td>" for a in ALLERGENS) +
        "</tr>" for r in rows)
    doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>Allergen matrix - {e(venue)}</title><style>
@page {{ size: A4 landscape; margin: 12mm; }}
body {{ font: 11px/1.3 Arial, sans-serif; color: #111; }}
h1 {{ font-size: 18px; margin: 0 0 4px; }} .meta {{ color: #444; margin-bottom: 10px; }}
table {{ border-collapse: collapse; width: 100%; }} th, td {{ border: 1px solid #999; padding: 4px; text-align: center; }}
th {{ height: 110px; vertical-align: bottom; background: #f2f2f2; }} th span {{ writing-mode: vertical-rl; transform: rotate(180deg); }}
td.dish {{ text-align: left; font-weight: bold; white-space: nowrap; }} td.c {{ background: #ffd6d6; font-size: 14px; }} td.m {{ background: #fff2c2; }}
tr:nth-child(even) td.dish {{ background: #fafafa; }} .foot {{ margin-top: 10px; font-size: 10px; color: #333; }}
</style></head><body>
<h1>Allergen information - {e(venue)}</h1>
<div class="meta">● contains &nbsp; ◐ may contain (cross-contact) &nbsp;·&nbsp; Produced {date.today():%d %B %Y} &nbsp;·&nbsp; Reviewed by: ____________ &nbsp; Date: ________</div>
<table><tr><th class="dish">Dish</th>{head}</tr>{body}</table>
<div class="foot">If you have a food allergy or intolerance, please speak to a member of staff before ordering. Recipes and suppliers can change; this chart is reviewed whenever they do.</div>
</body></html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("recipes")
    ap.add_argument("ingredients")
    ap.add_argument("--out", default="allergen-matrix")
    ap.add_argument("--venue", default="Our venue")
    ap.add_argument("--include-sub-recipes", action="store_true", help="also list sub-recipes as rows")
    a = ap.parse_args(argv)
    try:
        recipes, ingredients = load(a.recipes, a.ingredients)
        rows, unknown, unsourced = build(recipes, ingredients, menu_only=not a.include_sub_recipes)
    except (MatrixError, KeyError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    if unknown:
        print("ERROR: these ingredients have no allergen spec - add them to the ingredients file (never assume 'none'):", file=sys.stderr)
        for u in unknown:
            print(f"  - {u}", file=sys.stderr)
        return 3
    write_csv(rows, f"{a.out}.csv")
    write_html(rows, f"{a.out}.html", a.venue)
    print(f"Wrote {a.out}.csv and {a.out}.html ({len(rows)} dishes)")
    if unsourced:
        print("WARNING: no spec-sheet source recorded for: " + ", ".join(unsourced))
    return 0


if __name__ == "__main__":
    sys.exit(main())

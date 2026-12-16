"""Tests for the scripts bundled in the skill packs (run from the repo root: pytest -q)."""

import csv
import importlib.util
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "plugins"


def load(rel: str):
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = mod  # dataclasses needs the module registered
    spec.loader.exec_module(mod)
    return mod


matrix = load("hospitality-ops/skills/allergen-matrix/scripts/build_matrix.py")
rota = load("hospitality-ops/skills/rota-planner/scripts/rota.py")
compare = load("hospitality-ops/skills/supplier-price-compare/scripts/compare.py")
patches = load("msp-skills/skills/ninjaone-patch-summary/scripts/summarise_patches.py")
EX = ROOT / "hospitality-ops/skills"


# ---------- allergen matrix ----------
def test_allergen_matrix_expands_sub_recipes(tmp_path):
    recipes, ingredients = matrix.load(EX / "allergen-matrix/examples/recipes.csv", EX / "allergen-matrix/examples/ingredients.csv")
    rows, unknown, unsourced = matrix.build(recipes, ingredients)
    by = {r["dish"]: r for r in rows}
    assert "House BBQ sauce" not in by, "sub-recipes are not menu rows"
    bun = by["Smoked brisket bun"]
    assert {"Gluten", "Eggs", "Milk", "Fish", "Mustard", "Sulphites"} <= bun["contains"]  # fish via Worcestershire sauce
    assert bun["may"] == {"Sesame"}
    assert by["Fish and chips"]["contains"] >= {"Fish", "Gluten"}
    assert by["Charred cauliflower"]["contains"] == {"Sesame"}
    assert by["Sticky toffee pudding"]["may"] == {"Tree nuts"}
    assert unknown == [] and unsourced == ["Pickles"]
    out = tmp_path / "m"
    assert matrix.main([str(EX / "allergen-matrix/examples/recipes.csv"), str(EX / "allergen-matrix/examples/ingredients.csv"), "--out", str(out)]) == 0
    html = (tmp_path / "m.html").read_text()
    assert "Sticky toffee pudding" in html and "◐" in html
    header = next(csv.reader(open(tmp_path / "m.csv")))
    assert len(header) == 15


def test_allergen_matrix_refuses_unknown_ingredients(tmp_path):
    r = tmp_path / "r.csv"
    i = tmp_path / "i.csv"
    r.write_text("dish,ingredient\nSalad,Mystery dressing\n")
    i.write_text("ingredient,allergens,may_contain,source\nLettuce,,,x\n")
    assert matrix.main([str(r), str(i), "--out", str(tmp_path / "o")]) == 3
    i.write_text("ingredient,allergens,may_contain,source\nMystery dressing,bananas,,x\n")
    assert matrix.main([str(r), str(i), "--out", str(tmp_path / "o")]) == 2


# ---------- rota ----------
def test_rota_fills_and_respects_rules():
    staff = rota.parse_staff(EX / "rota-planner/examples/staff.csv")
    unfilled = rota.plan(staff, rota.parse_shifts(EX / "rota-planner/examples/shifts.csv"))
    r = rota.report(staff, unfilled, rota.check(staff))
    mia = next(p for p in staff if p.name == "Mia")
    for s in mia.shifts:  # 17-year-old: never past 22:00, max 8h/day
        assert not rota.overlaps_night(s["start"], s["end"])
    assert all("rest between" not in i for i in r["issues"]), r["issues"]
    assert r["total_cost"] > 0
    # 10 shift rows with headcount -> 14 slots; whatever isn't filled must be reported
    assert len(unfilled) + sum(len(p.shifts) for p in staff) == 14


def test_rota_check_flags_breaches(tmp_path):
    staff_csv = tmp_path / "s.csv"
    staff_csv.write_text("name,role,age,hourly_rate,max_hours_week,available\nSam,bar,17,9,40,any\nJo,bar,30,12,48,any\n")
    rota_csv = tmp_path / "r.csv"
    rota_csv.write_text("name,day,role,start,end\nJo,Fri,bar,17:00,02:00\nJo,Sat,bar,10:00,18:00\nSam,Sat,bar,16:00,23:00\n")
    staff = rota.parse_staff(staff_csv)
    rota.load_existing(staff, rota_csv)
    r = rota.report(staff, [], rota.check(staff))
    issues = r["issues"]
    assert any("Jo: only 8.0h rest" in i for i in issues)
    assert any("Jo:" in i and "20-minute break" in i for i in r["breaks"])
    assert any("Sam (under 18)" in i and "30-minute break" in i for i in r["breaks"])
    assert any("Sam (under 18)" in i and "22:00 and 06:00" in i for i in issues)


# ---------- supplier compare ----------
@pytest.mark.parametrize("pack,expected", [
    ("12 x 1L", (12.0, "L")), ("6x2.5kg", (15.0, "kg")), ("24 x 330ml", (7.92, "L")), ("20 L", (20.0, "L")),
    ("500g", (0.5, "kg")), ("case of 80", (80.0, "each")), ("each", (1.0, "each")), ("box", None),
])
def test_parse_pack(pack, expected):
    assert compare.parse_pack(pack) == expected


def test_compare_finds_savings():
    with open(EX / "supplier-price-compare/examples/quotes.csv", newline="") as f:
        res = compare.compare(list(csv.DictReader(f)))
    oil = res["products"]["Rapeseed frying oil"]
    assert oil["cheapest"] == "Bidfood" and oil["current"] == "Brakes"
    assert oil["saving_pct"] == pytest.approx(10.7, abs=0.1)
    assert oil["saving_per_year"] == pytest.approx(3 * 20 * (38.99 / 20 - 34.80 / 20) * 52, rel=1e-3)
    assert res["products"]["Tonic water"]["cheapest"] == "Booker"
    assert res["products"]["Lemons"]["cheapest"] == "Local grocer"  # 17.5p vs 22p each
    assert any(u.get("product") == "Napkins" for u in res["unparsed"])


# ---------- NinjaOne patches ----------
def test_patch_summary():
    with open(ROOT / "msp-skills/skills/ninjaone-patch-summary/examples/patches.csv", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        cols, missing = patches.map_columns(reader.fieldnames)
        rows = list(reader)
    assert not missing
    s = patches.summarise(rows, cols, 30, date(2026, 12, 16))
    cl = s["Copper Lantern"]
    assert cl["devices"] == 5
    assert cl["compliant"] == 2  # OFFICE-01/02 failed critical, MGR-LAPTOP pending security
    assert cl["pending_reboot"] == ["CL-TILL-01"]
    assert list(cl["stale_devices"]) == ["CL-MGR-LAPTOP"]
    assert cl["repeated_failures"] == {"KB5034441 Security Update": ["CL-OFFICE-01", "CL-OFFICE-02"]}
    assert len(cl["failed_other"]) == 1
    assert s["Tattu Leeds"]["compliance_pct"] == 100.0
    assert "Same patch failing" in patches.to_markdown(s, 30)


def test_patch_summary_reports_missing_columns(tmp_path, capsys):
    p = tmp_path / "x.csv"
    p.write_text("foo,bar\n1,2\n")
    assert patches.main([str(p)]) == 2
    assert "Could not find columns" in capsys.readouterr().err

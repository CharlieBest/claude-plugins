---
name: menu-gp-calculator
description: Cost dishes and drinks, calculate gross profit (GP%) the UK way (ex-VAT), suggest prices that hit a target GP, and run menu engineering (stars, ploughhorses, puzzles, dogs) from sales. Use for menu pricing, recipe costing, "what's our GP", price increases, or which dishes to cut.
---
# Menu GP calculator

All the maths is in the script, so don't do GP sums in your head.

```bash
python3 scripts/menu_gp.py --ingredients ingredients.csv --recipes recipes.csv --menu menu.csv --target 70 [--vat 20] [--round 0.50|0.25|0.95]
```

Inputs (see `examples/`):
- `ingredients.csv`: `ingredient,pack_cost,pack_size,unit,yield_pct`. Pack cost is ex-VAT. Units are g, kg, ml, l or each. `yield_pct` is the usable % after trim and waste (default 100).
- `recipes.csv`: `dish,ingredient,qty,unit`, one row per ingredient per portion.
- `menu.csv`: `dish,price,sold`. `price` is the menu price **including VAT**, and `sold` (optional) is the portions sold in the period.

What it gives you:
- **Cost per portion** and **GP%**, where `GP% = (price ex VAT − cost) ÷ price ex VAT`. UK menu prices include 20% VAT, and GP is always worked out ex-VAT.
- **Suggested price** to hit the target GP, rounded to a sensible menu price.
- **Menu engineering** (when `sold` is given), using Kasavana & Smith: popularity is measured against 70% of the average mix, and profit is the cash GP per portion against the weighted average.
  - ⭐ Star: keep it and feature it.
  - 🐴 Ploughhorse: popular but low margin. Re-cost it, or nudge the price or portion.
  - 🧩 Puzzle: profitable but not selling. Move it on the menu, rename it, or get staff to recommend it.
  - 🐶 Dog: cut it or rework it.

Typical UK targets are around 65–70% GP on food, 70–75% on wet (drinks), and 80%+ on soft drinks and hot drinks. Use the venue's own targets if they have them.

When writing it up, lead with the 3 dishes that cost the most margin, then give the price changes in a table. Say what a price change would mean in £ per week at current sales.

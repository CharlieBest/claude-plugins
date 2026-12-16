---
name: supplier-price-compare
description: Compare supplier quotes or price lists for a bar or restaurant on a like-for-like unit price (per kg, litre or item), find the cheapest supplier per product, and calculate the saving vs the current supplier. Use for supplier comparison, price lists, "are we paying too much", food/drink cost, procurement.
---

# Supplier price comparison

Pack sizes make prices hard to compare: "12 × 1 L at £14.40" vs "6 × 2 L at £13.50". Normalise everything to a unit price first.

## Input CSV
`product,supplier,pack,price,current` where:
- `pack` is free text such as `12 x 1L`, `6x2.5kg`, `10kg`, `24 x 330ml`, `case of 6`, `each`
- `price` is the pack price (be consistent: **all ex-VAT or all inc-VAT**, and ask if unsure)
- `current` is `yes` for the supplier they use today (optional)
- optional `usage_per_week`, in packs or units, to estimate the annual saving

## Run
```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/supplier-price-compare/scripts/compare.py quotes.csv [--json]
```
For each product it gives the unit price per supplier (£/kg, £/L or £/each), the cheapest, and the saving vs current in % and, if usage is given, £ per year. Packs it can't parse are listed. Ask the user rather than guess.

## Advise, don't just rank
- Cheapest isn't always best. Ask about minimum order, delivery days, quality and brand (guests notice a house gin swap), payment terms, and price-lock periods
- Group the savings: "switching these 5 lines saves about £3,100/year, mostly the frying oil and the mixers"
- Spot products where one supplier is cheapest across the board, since consolidating orders can unlock better terms
- Recommend re-quoting quarterly, because prices move

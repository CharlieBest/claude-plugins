---
name: allergen-matrix
description: Build a UK 14-allergen matrix for a menu from recipes and ingredient specs, as CSV and a printable HTML chart, flagging unknown ingredients and may-contain risks. Use for allergen matrix, allergen chart, allergen menu, Natasha's Law, PPDS labels, or "which dishes contain nuts/gluten".
---

# Allergen matrix (UK)

The UK requires the **14 regulated allergens** to be declared:
celery, cereals containing gluten, crustaceans, eggs, fish, lupin, milk, molluscs, mustard, tree nuts, peanuts, sesame, soya, and sulphur dioxide/sulphites (above 10 mg/kg or 10 mg/litre).

> **Important:** this is a tool to help a business keep its records, not a replacement for its own allergen management. Every value must come from **supplier specification sheets and labels**, checked by someone responsible. Recipes change and suppliers substitute products. Always say this in your output.

## Inputs

1. **Recipes CSV**: `dish,ingredient` (one row per ingredient, sub-recipes allowed as ingredients)
2. **Ingredients CSV**: `ingredient,allergens,may_contain,source`, where `allergens` and `may_contain` are `;`-separated names from the 14 (aliases like `gluten`, `nuts`, `dairy`, `sulphites` are fine) and `source` is the spec sheet or label reference

If the user gives a menu in prose, build these CSVs with them first, and **mark every allergen you infer as "unconfirmed"** until they confirm it against a spec sheet.

## Run

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/allergen-matrix/scripts/build_matrix.py recipes.csv ingredients.csv --out allergen-matrix [--venue "The Copper Lantern"]
```
This writes `allergen-matrix.csv` and `allergen-matrix.html` (A4 landscape, print-ready, with a date and review line). Sub-recipes (a dish used as an ingredient, like "house mayo") are expanded recursively. The script:
- **fails loudly** on ingredients missing from the ingredients file. Never treat unknown as "none"
- shows **may contain** separately (◐) from contains (●)
- warns about ingredients with no `source`

## After running
- List any **unknown ingredients** and **unsourced** rows first, as blocking issues
- Point out dishes that are free from the most common allergens (e.g. "gluten-free options: …"), but only when there's no may-contain risk for that allergen
- Remind them: review the matrix whenever a recipe or supplier changes, and record the review date
- For food **prepacked for direct sale** (PPDS, e.g. made in the morning and packaged on site), Natasha's Law requires a label with the full ingredients list, with allergens emphasised. Offer to draft label text.

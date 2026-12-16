---
name: rota-planner
description: Plan a weekly staff rota for a bar, restaurant or hotel from staff availability and expected cover, checking UK Working Time Regulations (rest periods, breaks, young workers) and labour cost. Use for rota, shift planning, staff schedule, "who's working Saturday", or checking an existing rota for breaches.
---

# Rota planner (UK)

## Inputs (CSV)

**staff.csv**: `name,role,age,hourly_rate,max_hours_week,available` where `available` is `;`-separated day ranges, e.g. `Mon 16:00-23:59;Fri 12:00-02:00;Sat 10:00-02:00`. Use `any` for fully flexible. Roles can be multiple: `bar;floor`.

**shifts.csv**: `day,role,start,end,headcount`, e.g. `Sat,bar,18:00,02:00,3`. Base this on bookings and covers. If the user only gives covers, suggest headcount using their ratios (ask for them, e.g. 1 floor staff per 20 covers).

## Run
```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/rota-planner/scripts/rota.py staff.csv shifts.csv [--check existing_rota.csv] [--json]
```
It fills shifts fairly (fewest hours first, within availability and limits), then checks **every** person's week:

| Rule (Working Time Regulations 1998) | Adult (18+) | Young worker (16–17) |
|---|---|---|
| Daily rest between shifts | 11 hours | 12 hours |
| Rest break | 20 min if the day is over 6 h | 30 min if over 4.5 h |
| Max working time | 48 h/week averaged (can opt out) | 8 h/day, 40 h/week (no opt-out) |
| Night work | - | Flag shifts between 22:00 and 06:00 for review |

It also reports unfilled shifts, total hours and labour cost per person and per day.

## Present the result
1. **Unfilled shifts** and **breaches** first, with a suggested fix (swap X and Y, add an agency shift)
2. The rota as a day × person table
3. Labour cost vs. the user's target (ask for it, e.g. % of forecast sales)

This checks the main WTR rules. It isn't legal advice. Contracts, opt-out agreements and the young-worker night-work exceptions for hospitality need the employer's own check.

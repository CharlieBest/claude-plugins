---
name: client-qbr
description: Build a quarterly business review (QBR) for an MSP client from ticket and device data - SLA performance, ticket trends, recurring issues, device and patch health, Windows 10 and ageing kit, and a costed roadmap. Use for "QBR", "quarterly review", "account review", or "client report" requests.
---
# Client QBR

## 1. Get the data
- **Live** (best): with the `halopsa` plugin, use `search_tickets` / `client_summary` for the client (open_only=false). With `ninjaone`, use `devices` + `patch_compliance` for the org. Save the results to `tickets.csv` / `devices.csv` in the columns below.
- **Exports**: HaloPSA ticket report CSV and a NinjaOne device export work too. Map their columns to these names first.

`tickets.csv`: `id,opened,closed,priority,category,sla_met,summary` (dates ISO or dd/mm/yyyy; sla_met yes/no; closed empty if open)
`devices.csv`: `name,type,os,purchase_year,patches_pending,last_seen_days` (type: workstation/server/laptop/firewall/switch/ap)

## 2. Crunch it
```bash
python3 scripts/build_qbr.py --client "Tattu" --quarter 2026-Q4 --tickets tickets.csv --devices devices.csv > qbr.md
```
The script calculates everything (SLA %, resolution times, trends, top issues, estate risk) and writes rule-based recommendations. **Never make the numbers up yourself.**

## 3. Write it up
Keep the script's numbers. Add the human parts:
- **Headline** (3 bullets): what went well, what didn't, the one thing you need from them.
- **Roadmap**: next quarter's projects with rough budget ranges, ordered by risk reduction (Windows 10 replacements, unsupported firewalls, MFA gaps from the `m365-admin` health check, backups).
- Tone: a partner, not a vendor. Plain English, no acronyms without explanation, no blame.
- Hospitality clients: tie issues to trading impact ("2 EPOS outages on Saturdays").

Finish by offering a 1-page version for the owner and the full version for the ops manager.

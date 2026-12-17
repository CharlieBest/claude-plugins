---
description: Security health check of a client's Microsoft 365 tenant, with a score and the fixes that matter
argument-hint: "<tenant name | all>"
allowed-tools: mcp__plugin_m365-admin_m365__health_check, mcp__plugin_m365-admin_m365__list_tenants, mcp__plugin_m365-admin_m365__stale_accounts
---
Run a Microsoft 365 health check for: "$ARGUMENTS" (if it says "all" or is empty, call `list_tenants` and check each).

For each tenant call `health_check`, then `stale_accounts`. Then use the **m365-security-review** skill to write it up:
a score, the top 3 fixes in order, money saved from wasted licences, and anything urgent (admins without MFA, suspicious forwarding)
at the very top in bold. With several tenants, finish with a league table so I know which client to call first.

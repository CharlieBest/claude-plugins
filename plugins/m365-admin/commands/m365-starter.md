---
description: Set up a new starter in a client tenant (account, licence, groups)
argument-hint: "<tenant> <name> <job title>"
allowed-tools: mcp__plugin_m365-admin_m365__create_user, mcp__plugin_m365-admin_m365__licence_report, mcp__plugin_m365-admin_m365__list_users
---
New starter: "$ARGUMENTS".

1. Work out the tenant, display name and UPN. Copy the UPN format from existing users (`list_users`), e.g. firstname.lastname@.
2. Check there's a spare licence with `licence_report`. If none are spare, stop and tell me what to buy.
3. Show me the plan (UPN, licence, groups) and **wait for my OK** before calling `create_user`.
4. After creating, give me the temporary password once, and a 3-line welcome message for the manager. Don't include the password in it.

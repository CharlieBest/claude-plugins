---
description: Offboard a leaver safely (block, sign out, out-of-office, licences) with a checklist
argument-hint: "<tenant> <user> [out-of-office text]"
allowed-tools: mcp__plugin_m365-admin_m365__offboard_user, mcp__plugin_m365-admin_m365__list_users
---
Leaver: "$ARGUMENTS".

1. Find the exact user with `list_users` (search). If more than one matches, ask me which.
2. Read back the **exact UPN** and what will happen, and wait for me to type the UPN to confirm.
3. Call `offboard_user` with `confirm_upn` set to what I typed.
4. Finish with the "still manual" checklist as tick boxes, ready to paste into the HaloPSA ticket.

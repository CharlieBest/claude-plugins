---
name: m365-security-review
description: Turn Microsoft 365 health-check results into a client-ready security review - score, prioritised fixes, plain-English risks, licence savings. Use after the m365-admin health_check tool, or when someone pastes Secure Score / MFA / admin data and asks what to do.
---
# Microsoft 365 security review

Write for a hospitality owner or GM, not an IT person. Each finding gets **what it means for the business**, then **the fix**.

## Order of priority (fix in this order)
1. **Suspicious inbox rules** (forwarding outside, hiding invoice/payment mail). Treat as a possible live compromise: reset the password, revoke sessions, check sign-in logs, and look for sent fraud emails. Tell the client today.
2. **Admins without MFA**: one phished admin means the whole tenant is lost.
3. **MFA not enforced** (no Security Defaults or Conditional Access).
4. **Legacy auth not blocked**: it bypasses MFA.
5. Users without MFA registered, and SMS-only MFA (move to Microsoft Authenticator).
6. Too many or too few Global Admins (aim for 2–4, including a break-glass account).
7. Stale accounts (no sign-in for 90+ days): disable them.
8. Licences on disabled accounts: remove them and give the client the saving.

## Score bands
- 90–100: good, keep it up
- 70–89: fix within a month
- 50–69: fix this week
- under 50: urgent, book a call today

## Output
```
# Microsoft 365 security review – <client> – <date>
Score: NN/100 (<band>)
## Do today
## Do this month
## Good news
## Money
```
Never paste full user lists into a client document. Give counts, and name only the admins and the affected mailboxes.
State what you could NOT check (e.g. mailbox-level forwarding needs Exchange Online PowerShell).

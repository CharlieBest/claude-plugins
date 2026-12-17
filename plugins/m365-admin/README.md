# m365-admin

Microsoft 365 / Entra ID across all your client tenants, from Claude Code.

| Command | What you get |
|---|---|
| `/m365-health tattu` (or `all`) | A score out of 100, the top fixes, suspicious forwarding rules, admins without MFA, wasted licences |
| `/m365-starter tattu Jo Bloggs, Bar Manager` | Account + licence + groups after you approve the plan, and a temporary password |
| `/m365-leaver tattu jo.bloggs@...` | Block, revoke sessions, out-of-office, licences, plus the manual checklist |

## Setup (once, in your MSP tenant)
1. Entra admin centre → App registrations → New → **Accounts in any organizational directory (multi-tenant)**.
2. API permissions → Microsoft Graph → **Application**:
   - Reports: `User.Read.All`, `Directory.Read.All`, `AuditLog.Read.All`, `Reports.Read.All`, `UserAuthenticationMethod.Read.All`, `Policy.Read.All`, `MailboxSettings.Read`, `Mail.ReadBasic.All` (inbox rules), `IdentityRiskyUser.Read.All` (optional, P2)
   - Writes (only if you enable them): `User.ReadWrite.All`, `Group.ReadWrite.All`, `MailboxSettings.ReadWrite`, `Directory.ReadWrite.All`
3. Certificates & secrets → new client secret.
4. In **each client tenant**, a Global Admin opens `https://login.microsoftonline.com/<client-tenant-id>/adminconsent?client_id=<your-app-id>` and approves.
5. `/plugin install m365-admin@charliebest-plugins`, then fill in the client ID, the secret and `tattu=<tenant-id>, hickorys=<tenant-id>`.

When you move to GDAP / Azure Lighthouse, keep the same app and consent flow. Only the tenant list changes.

## Safety
- Read-only unless you switch on **Allow starter / leaver actions**. Claude Code still asks before every write.
- Offboarding refuses to run unless the exact UPN is typed back (`confirm_upn`), so a vague "offboard Sam" can't hit the wrong Sam.
- Reports that need P1/P2 or an extra permission degrade to a note instead of failing.
- Not covered by Graph: mailbox-level forwarding (`ForwardingSmtpAddress`) and converting to a shared mailbox. The reports say so.

---
name: m365-starter-leaver
description: Plan and script Microsoft 365 / Entra ID new starters and leavers for a client tenant - account, licences, groups, mailbox, OneDrive, devices, MFA - with checklists and Microsoft Graph / Exchange Online PowerShell. Use for "new starter", "new user", "onboard", "leaver", "offboard", "disable user", "convert mailbox to shared".
---

# M365 starters and leavers

Produce a **checklist plus a script** the engineer runs. Never assume tenant details: confirm them.

## 1. Gather (ask once, in one message)

**Starter**: full name, preferred first name, job title, department, manager, start date, site/venue, licence (Business Basic / Standard / Premium), groups and shared mailboxes, Teams, distribution lists, device (new, reassigned, BYOD), phone number for MFA, usage location (GB unless stated), and the HaloPSA ticket number.

**Leaver**: user, last working day (and time, if it's a hostile leaver), manager, who gets mailbox access, whether to forward mail and for how long, OneDrive handover, devices to collect or wipe, licences to free, and the ticket number. **Hostile or urgent leaver = do access removal immediately, then the rest.**

Check the tenant's naming convention (`firstname.lastname@`, `f.lastname@`) by looking at existing users, or ask.

## 2. Checklists

### New starter
- [ ] Create the user (UPN, display name, job title, department, manager, usage location)
- [ ] Temporary password with **force change at next sign-in**, sent via the agreed secure route (never in the ticket)
- [ ] Assign licence (check spare licences first: `Get-MgSubscribedSku`)
- [ ] Security groups, Microsoft 365 groups and Teams, distribution lists, shared mailbox permissions
- [ ] MFA registration covered by Conditional Access / security defaults. Confirm the user can register on day one
- [ ] Device: Intune/Autopilot enrolment or NinjaOne policy assignment; BYOD → app protection only
- [ ] Email signature, if the tenant uses a signature tool
- [ ] Update the HaloPSA ticket with everything done, plus the user's site and asset

### Leaver (in this order)
1. [ ] **Block sign-in** and **revoke sessions** (stops access on all devices within minutes)
2. [ ] Reset the password, and remove MFA methods and registered devices if there's any risk
3. [ ] Convert the mailbox to **shared** (keeps mail and needs no licence under 50 GB without archive/hold), and grant the manager Full Access
4. [ ] Auto-reply and/or forwarding as approved, with an end date
5. [ ] OneDrive: give the manager access before the licence is removed. Deleted users' OneDrives follow the tenant retention setting (30 days by default)
6. [ ] Remove from groups and distribution lists. Hide from the GAL if the mailbox stays shared
7. [ ] **Remove licences** last, after conversion and handover
8. [ ] Devices: retire or wipe in Intune/NinjaOne; collect hardware
9. [ ] Check shared credentials they knew (Wi-Fi PSK, alarm codes, EPOS logins, shared admin accounts) and rotate them
10. [ ] Record everything on the ticket

## 3. Scripts

Fill in the templates. Never put real passwords in a script you save:
- [scripts/New-Starter.ps1](scripts/New-Starter.ps1)
- [scripts/Remove-Leaver.ps1](scripts/Remove-Leaver.ps1)

Both support `-WhatIf`-style dry runs (`-DryRun`) and print each step. Requires the `Microsoft.Graph` and `ExchangeOnlineManagement` modules. Connect with the admin account for **that client's tenant** (per-tenant admin, or GDAP/Lighthouse if the MSP has it). Double-check the tenant before running.

## Output format

1. Confirmed details table
2. Checklist with ticks for anything already done
3. The filled-in script
4. A short client-facing note for the ticket ("Account created for…, they'll be asked to set up MFA at first sign-in…")

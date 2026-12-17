---
name: change-request
description: Write a change request for the CAB (change advisory board) - risk score, change type (standard/normal/emergency), approvals needed, a maintenance window that avoids trading hours, implementation steps, test plan, rollback and comms. Use for "change request", "RFC", "CAB", "maintenance window", "change plan" for firewalls, M365, servers, Wi-Fi or EPOS.
---
# Change request

## 1. Score the risk (don't guess)
```bash
python3 scripts/risk_score.py --users 40 --services "epos,wifi" --tested lab --rollback tested --vendor-change no --hours out --outage-mins 10
```
It returns the risk level, the change type, who must approve, and a recommended window. Use those values in the document.

Flags: `--users` affected • `--services` comma list (epos, payments, wifi, internet, email, phones, cctv, booking, other) • `--tested` none|lab|pilot|done-before • `--rollback` none|untested|tested • `--vendor-change` yes|no (firmware/major version) • `--hours` in|out (inside trading hours?) • `--outage-mins` expected downtime • `--emergency` if it fixes a live P1 or an actively exploited CVE.

## 2. Write it with this template
```
# CR-<id>: <title>
Client/site | Requested by | Implementer | Date raised
**Change type:** <standard/normal/emergency>   **Risk:** <level> (<score>/100)   **Approvals:** <list>
## Why
## What changes (exact)            ← firewall: FortiOS CLI blocks (use fortios-change-plan if installed)
## Window                          ← from the script; hospitality: never Fri/Sat or during service
## Pre-checks                      ← backups taken (config/VM snapshot), current state recorded, people on standby
## Implementation steps            ← numbered, each with expected result
## Test plan                       ← how we know it worked (EPOS test payment, guest Wi-Fi join, VPN up, mail flow)
## Rollback                        ← exact steps + decision point ("if X isn't working by HH:MM, roll back")
## Comms                           ← who is told, before and after; sample message for the venue manager
## Risks & mitigations
```

Rules:
- Every step must be reversible or have an explicit point of no return, called out in bold.
- If there's no rollback, the risk is at least High, whatever the score says.
- Payments/EPOS changes: arrange a test transaction with the venue before closing the change.

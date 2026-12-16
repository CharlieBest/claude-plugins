---
name: halopsa-triage
description: Triage incoming service desk tickets for an MSP using HaloPSA - categorise, set priority from impact and urgency, route to the right team, spot duplicates and major incidents, and draft the first response. Use when given a new ticket, an email to the helpdesk, or a batch of tickets to sort.
---

# HaloPSA ticket triage

For each ticket, produce a **triage decision** and a **first response**. Be consistent: the same problem always gets the same category and priority.

## 1. Read and classify

Extract: client, site/venue, user, affected service, what's broken, when it started, how many people are affected, and any error text. Note what's **missing**.

| Category | Examples |
|---|---|
| Network / Connectivity | internet down, Wi-Fi, VPN, FortiGate, SD-WAN, card machines offline because of network |
| EPOS / Payments | tills, card terminals, kitchen screens, booking system |
| Microsoft 365 | Outlook, Teams, OneDrive/SharePoint, licensing, sign-in/MFA |
| Accounts / Access | new starter, leaver, password reset, permissions |
| Hardware | laptop, printer, screen, phone |
| Security | phishing, suspected compromise, malware alert, lost device |
| CCTV / Building | NVR, cameras, door access |
| Request / Purchase | quote, new equipment, change request |

## 2. Priority = impact × urgency

| | **Urgent** (stops trading or service now) | **Soon** (workaround exists) | **Can wait** |
|---|---|---|---|
| **Whole venue / many users** | **P1** | P2 | P3 |
| **One team / one system** | P2 | P3 | P4 |
| **One user** | P3 | P3 | P4 |

Hospitality rules of thumb:
- Card payments, EPOS or internet down **during or just before service** = **P1**
- Booking system down = P1 on a Friday or Saturday evening, P2 otherwise
- **Security**: a suspected compromised account or ransomware alert is always at least **P2**, and **P1** if spreading or confirmed
- Leaver with access concerns (dismissal, hostile) = P2, act immediately
- A VIP or GM flag doesn't change the priority, but note it for routing

## 3. Major incident check

Look across the batch. **Three or more tickets** from different users or sites with the same symptom within about 30 minutes means a likely shared cause (ISP, M365 outage, FortiGate, a change). Recommend **one parent ticket**, link the others as children, and check:
- Microsoft 365 Service Health / status page
- ISP status
- Recent changes or patches (NinjaOne)

## 4. Routing

- Network / FortiGate / CCTV → Network team
- M365 / Accounts → Service Desk 1st line (escalate to 2nd line if tenant-wide or Conditional Access)
- Security → Security lead + Service Desk; **don't** tell the user to delete anything yet
- EPOS → Service Desk, then the vendor if it's an application fault
- Requests → Account Manager, if a quote is needed

## 5. Output

```
Ticket: <id/subject>
Client / site: ...
Category: ...    Priority: P? (impact: ..., urgency: ...)
Team: ...        Major incident?: no / likely - group with #...
Missing info: ...
Next action: ...
First response:
  <message to the user>
```

## First response rules
- Reply within the SLA. Plain English, no jargon, and say what happens next and when.
- Ask for the missing info in **one** message, as a short list.
- For P1: give a time for the next update ("We'll update you by 14:30") and phone the site.
- Security: tell them not to click anything else, and not to turn off or wipe the device. Leave it on and disconnect it from the network if possible.
- Never ask for passwords. Never paste a password into a ticket.

---
name: incident-report
description: Write a clear, client-friendly incident report (and an internal technical version) after an IT outage or security incident - timeline, impact, cause, fix, and actions to prevent it happening again. Use when asked for an incident report, post-incident review, RCA, outage summary or "write this up for the client".
---

# Incident report

Write **two versions** from the same facts unless asked for only one:
1. **Client version**: for a venue's GM or owner. No jargon, honest, reassuring without spin, one page.
2. **Internal version**: for engineers. Exact timeline, technical root cause, lessons, ticket and change links.

## Gather the facts first

From the ticket notes, chat and logs, get: when it started, when it was noticed (and by whom), when it was fixed, what was affected (sites, systems, people, trading), what was done, the root cause (or "still under investigation"), and anything still outstanding. **If something isn't known, say so.** Never invent times or causes.

## Client version

Use [template](template.md). Rules:
- **First paragraph = the answer**: what happened, how long it lasted, whether it's fixed, and whether any data was affected.
- Translate impact into their world: "card machines at the Manchester venue couldn't take payments from 19:05 to 19:40 on Friday", not "WAN1 SLA failure".
- Explain the cause in one or two plain sentences. An analogy is fine.
- Apologise once, sincerely, for the impact. Don't grovel. Never blame a named person.
- **Actions**: what we're doing so it doesn't happen again, with owners and dates. Include anything **they** need to do or decide (e.g. approve a backup 4G line).
- For security incidents involving personal data: say whether personal data was involved, and if it may have been, recommend they consider their **UK GDPR** obligations (ICO reporting within 72 hours of becoming aware, where required) and offer to help. Don't give a legal conclusion.

## Internal version

```
INC-<id> - <title>
Severity: P? | Duration: hh:mm | Detected by: monitoring/client/engineer
Timeline (UTC/local): HH:MM event ... (one line each)
Root cause: <technical>  Contributing factors: <...>
What went well / what didn't
Actions: [owner] [due] [ticket]
```
Blameless: describe systems and decisions, not people's failings.

## Tone check before sending
- Could a non-technical owner read it in 2 minutes and know what happened and what's next? 
- Every time, number and claim backed by the notes?
- No internal hostnames, IPs, serial numbers or other clients' names in the client version?

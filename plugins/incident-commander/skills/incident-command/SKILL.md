---
name: incident-command
description: Incident command process for outages and major incidents - severity levels, roles, the first 15 minutes, comms cadence, status-page writing, escalation and handover. Use when something is down or degraded, when declaring or running an incident, writing an outage update for customers, or deciding severity or escalation.
---

# Incident command

The incident log lives in `.incidents/` and is managed by `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/incident.py"`. Log facts as they arrive. The timeline is the source of truth for status updates and the postmortem.

## Severity
| Level | Meaning | Status updates | Who's involved |
|---|---|---|---|
| SEV1 | Everyone affected with no workaround, data exposed at scale, or safety | every 30 min | commander, comms lead, all relevant engineers; tell leadership |
| SEV2 | Many affected with revenue impact, or data at risk | every 60 min | commander plus engineers; comms lead if customer-facing |
| SEV3 | Contained impact, or a workaround exists | every 4 h | owning team |
| SEV4 | Minor, internal or cosmetic | none | normal ticket |

`incident.py severity` applies this matrix. When in doubt, go higher. Downgrading later is cheap, but under-reacting is not. Log severity changes as a `severity` event.

## Roles (one person can hold more than one in a small team)
- **Incident commander:** coordinates, decides and keeps the timeline. They don't debug. They ask "what do we know, what are we trying, what's next, when's the next update?"
- **Ops lead:** the hands-on investigation. Say what you're about to change before you change it.
- **Comms lead:** status page, customer and stakeholder updates. Posts on cadence even when there's no news.
- **Scribe:** logs events with times (Claude can do this).

## The first 15 minutes
1. Declare it and open the log (`/incident`). Note when impact **started**, not just when you noticed.
2. Assign roles and open one channel or bridge. All decisions go there.
3. **Stop the bleeding before finding the cause.** Roll back the last change, fail over, or disable the feature. Check "what changed?" (deploys, config, certs, DNS, provider status pages).
4. Post the first public update within 15 minutes, even if it only says "investigating".
5. Set a timer for the next update (`incident.py status` shows when it's due).

## Writing status updates
- Plain language: what's affected, who's affected, since when, what users can do, and when the next update is.
- No internal hostnames, IPs, ticket numbers, people's names, blame or guesses at the cause.
- Say "some customers" or "all customers" honestly. Don't minimise.
- Phases are **Investigating → Identified → Monitoring → Resolved**. Only use Resolved once it has been stable for an agreed time (e.g. 30 min for SEV1).
- `incident.py statuspage <id> <phase>` gives the factual skeleton. Fill the [brackets] and get approval before posting.

## Escalate when
- There's no progress after 30 min on a SEV1 or 60 min on a SEV2. Page the next tier or the vendor.
- The scope grows: more sites, more customers, or data involved. Re-run severity.
- Personal data may have been accessed or lost. Bring in the data protection lead. In the UK, a reportable breach must go to the ICO within 72 hours of becoming aware of it.

## Handover (shift change or a long incident)
Run `incident.py status` and `timeline`, then hand over in five lines: current state, the leading hypothesis, what's been tried, what's in progress, and the next update time.

## After
Resolve it in the log, then run `/postmortem <id>`. For SEV1 and SEV2, do the postmortem within 5 working days, while memories are fresh.

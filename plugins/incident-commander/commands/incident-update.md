---
description: Log what just happened in an incident and, if one is due, draft the next status-page update
argument-hint: "<INC-id> <what happened>"
allowed-tools: Bash(python3:*), Read
---

The CLI is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/incident.py"`.

1. Work out the incident ID (first word of `$ARGUMENTS`, or the only open one in `incident.py list`) and the event:
   - "found it / root cause is / it's the …" → `identified`
   - "fixed / workaround in / back up" → `mitigated` (only `resolved` once the commander confirms it's fully fixed and stable)
   - "watching it" → `monitoring`
   - "we did / restarted / rolled back" → `action`
   - "we'll / decided to" → `decision`
   - "called in / paged / vendor ticket" → `escalated`
   - "it's worse / now SEV1" → `severity` (text must include the new SEVn)
   - otherwise → `update` or `note`
2. Log it with `incident.py log <id> <type> "<fact>" [--at HH:MM] [--by <name>]`.
3. Run `incident.py status <id>`. If an update is due or overdue, or the state just changed (identified, monitoring, resolved), draft the public update with `incident.py statuspage <id> <phase>`, fill the brackets, and show it for approval. Log it as `statuspage` once posted.
4. If the event was `resolved`, suggest running `/postmortem <id>`.

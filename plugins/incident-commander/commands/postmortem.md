---
description: Write a blameless postmortem for an incident from its log, with a timeline, root cause analysis and owned action items
argument-hint: "<INC-id>"
allowed-tools: Bash(python3:*), Read, Write
---

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/incident.py" timeline $ARGUMENTS` (and `--json` if you need exact minutes).
2. Delegate to the **postmortem-writer** subagent with the timeline, the incident ID and anything the user has said about the cause. It writes `.incidents/<id>/postmortem.md` from the template in the `incident-command` skill.
3. Show the user the summary, the root cause and the action items. Ask them to confirm an owner and due date for each action. Unowned actions don't get done.
4. If the user says the postmortem is going to a client, offer a client version: no internal hostnames, IPs, policy IDs or people's names, and lead with impact, cause, fix and what changes.

# incident-commander

Runs an outage from first alert to postmortem. Claude acts as scribe and comms assistant. The commander stays in charge.

```
/plugin install incident-commander@charliebest-plugins
/incident card payments failing at the Manchester venue
/incident-update INC-20261217-0920 found it - SD-WAN failover blocked by policy 14
/postmortem INC-20261217-0920
```

| Piece | What it does |
|---|---|
| `/incident` | Asks only what's needed for severity, scores it with a fixed matrix (SEV1–4), opens the log, posts a tailored first-15-minutes checklist and drafts the first status update |
| `/incident-update` | Turns "we rolled back" or "found it" into typed timeline events, tracks state, and drafts the next public update when the cadence says it's due (30 min SEV1, 60 min SEV2, 4 h SEV3) |
| `/postmortem` | A **postmortem-writer** subagent writes a blameless review: 5-whys, contributing factors, detection gaps, and specific action items tagged prevent/detect/mitigate/process. It never invents facts (it writes `[unknown: ask …]`) and has a client-safe version on request |
| `incident-command` skill | Roles, severity, the first 15 minutes, comms rules, escalation triggers (including the UK ICO 72-hour breach rule), handover |
| `scripts/incident.py` | The log: `.incidents/<id>/timeline.jsonl` (commit it or attach it to the ticket), with TTD/TTA/TTM/TTR metrics, update-due tracking and status-page skeletons. Standard library only |

```
$ incident.py timeline INC-20261217-0920
| 09:05 | impact start | Customer impact began |
| 09:12 | detected     | Venue manager called the service desk |
| 09:20 | declared     | SEV1 declared by Charlie |
| 09:40 | identified   | SD-WAN primary link down; failover blocked by policy 14 |
| 09:55 | mitigated    | Policy 14 fixed; traffic on 4G backup |
Time to detect 7m · Time to mitigate 50m · Customer impact 50m
```

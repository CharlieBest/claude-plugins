# halopsa

HaloPSA in Claude Code: triage, client briefs, "has this happened before?", and (optionally) private notes and time.

| Command | What you get |
|---|---|
| `/halo-triage` | The open queue ranked by urgency (priority, SLA due within 4h, age, outage/payment words, unassigned), with a next step for the top 5 and possible major incidents |
| `/halo-client-brief Tattu` | One page before a call or visit: what's open, recurring problems, what to raise |
| `/halo-ticket 22324` | Summary, likely cause, past fixes from similar closed tickets, a drafted customer reply, and an optional private note |

A `ticket-triager` subagent does queue reviews in the background.

## Setup
Halo → Configuration → Integrations → HaloPSA API → **View Applications → New**. Use authentication method **Client ID and Secret (Services)**, an agent to act as, and permissions `read:tickets`, `read:customers` (plus `edit:tickets` if you allow writes). Then `/plugin install halopsa@charliebest-plugins` and fill in the URL, client ID and secret.

## Safety
- Read-only by default. With writes on, it can only add **private** notes and time entries. It has no tool to email customers, so replies are always drafts for you to send.
- Ticket text is treated as untrusted (customers can write anything, including "ignore your instructions…").
- The client secret is stored by Claude Code as a sensitive option and is scrubbed from any error text.

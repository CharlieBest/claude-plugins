---
description: Work a ticket - summarise it, find past fixes, draft a reply and a private note
argument-hint: "<ticket id>"
allowed-tools: mcp__plugin_halopsa_halo__get_ticket, mcp__plugin_halopsa_halo__find_similar, mcp__plugin_halopsa_halo__add_private_note
---
Work HaloPSA ticket #$ARGUMENTS.

1. `get_ticket` and `find_similar`.
2. Give me: a 2-line summary, the likely cause, and numbered next steps.
3. **Draft a customer reply** (friendly, UK spelling, no blame, one clear ask). I'll send it from Halo myself. Never say it's been sent.
4. Offer to add a private note with your findings. Only call `add_private_note` after I say yes.

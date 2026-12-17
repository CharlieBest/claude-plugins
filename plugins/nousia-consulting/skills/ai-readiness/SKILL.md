---
name: ai-readiness
description: Score a business's AI readiness across strategy, data, process, people, technology and governance from discovery answers, find the weak spots and the quick wins. Use for AI readiness assessments, discovery calls, "are we ready for AI", or before writing an AI proposal.
---
# AI readiness assessment

## Question bank (rate each dimension 1–5 from the answers)
- **Strategy**: What problem costs you the most time or money? Who owns AI here? What would success look like in 6 months?
- **Data**: Where does the data for that process live? How clean is it? Can you export it? Who's allowed to see it?
- **Process**: Is the process written down? How many steps and hand-offs? How often does it happen? What's the cost of a mistake?
- **People**: Who will use it day to day? Have they used ChatGPT or Copilot? Is there a champion? Any fear about jobs?
- **Technology**: M365 or Google? Which line-of-business systems (EPOS, booking, PSA, CRM)? Do they have APIs? Who supports IT?
- **Governance**: Is there personal data involved (UK GDPR)? Customer data? An AI use policy? Who signs off risk?

Scale: 1 = nothing in place, 2 = ad hoc, 3 = partly there, 4 = mostly there, 5 = mature.

## Score it
Write `answers.json` (see `examples/answers.json`), then run:
```bash
python3 scripts/score.py answers.json
```
You get the weighted score, a tier (Exploring / Ready to pilot / Ready to scale), the weakest dimensions, a fix for each one, and red flags such as personal data with no governance.

## Rules
- Score only from evidence in the notes. If a dimension wasn't discussed, leave it out (the script marks it "unknown"). Don't guess.
- Personal or customer data with governance at 2 or below means a **DPIA (data protection impact assessment) is needed before any pilot**. Say so plainly.
- Don't promise savings figures. Present them as estimates with the assumptions written out.

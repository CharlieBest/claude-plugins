---
name: ai-proposal
description: Write a priced AI consultancy proposal and statement of work (SoW) - phases, deliverables, days, price with contingency and VAT, assumptions, exclusions, acceptance criteria. Use after a readiness assessment, or when asked to quote, price or scope AI work.
---
# AI proposal + SoW

## 1. Price it (the script does the sums)
1. Copy `templates/rates.example.json` to `rates.json` and put in **your own** day rate, VAT status and contingency. The example numbers are placeholders, not advice.
2. Write `phases.json` with the phases, days and deliverables.
3. Run:
   ```bash
   python3 scripts/price.py phases.json rates.json
   ```
   It gives totals per phase, contingency, VAT, payment milestones, and checks for things like an evaluation step and a handover.

## 2. Shape the phases (a typical pattern)
1. **Discovery**: process mapping, data check, success metric.
2. **Pilot**: build one use case, with evals and guardrails. Also a DPIA if personal data is involved.
3. **Rollout**: integrations, training, documentation.
4. **Support**: a monthly retainer for monitoring, model updates and improvements.

## 3. Write it with `templates/proposal.md`
- Put the client's problem in their own words first. Then the outcome, then the plan. Price comes last.
- Acceptance criteria must be testable, e.g. "drafts 80% of the monthly report, rated usable by the account manager on 10 sample reports".
- Always include **assumptions** (client provides data access by date X), **exclusions** (licences for third-party tools, ongoing API costs), **data protection** (who is controller and who is processor, where the data goes, retention) and **change control**.
- No guaranteed savings. Give estimates and show the maths.

---
name: interview-prep
description: Preparing for technical interviews for Forward Deployed Engineer (FDE), AI engineer, platform engineer, system design and coding roles - what each loop tests, rubrics, answer frameworks, a question bank and how to practise. Use when someone is preparing for an interview, wants a mock interview, asks how to answer a system design or FDE case, or wants feedback on an interview answer.
---

# Interview prep

Mock interviews run through `/mock-interview` and the **interviewer** subagent, and scores are tracked by `scripts/scorecard.py`. Rubrics are in `rubrics/*.json` (view them with `scorecard.py rubric <name>`), and questions are in `references/questions.md`.

## What each loop is really testing
| Loop | What separates a hire from a no-hire |
|---|---|
| **FDE** | Finding the *real* customer problem and metric, shipping a thin slice fast, sound AI judgement (evals, failure modes, when *not* to use an LLM), talking to executives and engineers alike, and debugging live in someone else's environment |
| **Platform** | Treating the platform as a product for developers (golden paths, adoption), safe change at scale (IaC, progressive delivery), reliability (SLOs), security by default, cost |
| **System design** | Scoping before designing, numbers, finding the real bottleneck, explicit trade-offs, failure handling |
| **Coding** | Clarify, brute force, optimise, clean code, **test it yourself**, complexity |

## Answer frameworks (structure, not scripts)
**FDE case:** Clarify the business goal and success metric → understand the users and current workflow → map their constraints (data access, security, existing systems, team) → propose a thin slice that proves value in about two weeks → define evals and acceptance criteria *with* the customer → risks and fallbacks → how you'd roll out and hand over → what you'd feed back to product.

**Platform design:** Who are the developers and what slows them down (measure it) → the golden path (template → CI → deploy → observe) → infrastructure layout and tenancy → release safety → reliability and security defaults → adoption and migration plan → how you'd measure success (lead time, onboarding time, change failure rate).

**System design:** Requirements (functional, non-functional, numbers) → API → data model → high-level design → deep dive on the bottleneck → trade-offs → failure modes and operations.

**Behavioural (STAR, kept short):** Situation in 1 line, task in 1 line, **actions** (most of the time; say "I", not "we"), result with a number, what you learned.

## Practising well
- Do one type per session, timed, out loud. Score honestly with the rubric.
- Review the two weakest dimensions after each session, and pick the next question to target them (`/interview-progress`).
- Keep a story bank of 6–8 real stories (a hard customer, an outage you led, a disagreement, a failure, a fast delivery, an ambiguous project). Each story can answer several behavioural questions.
- For MSP or infrastructure backgrounds moving into FDE or platform: lead with customer-facing incident work, automation you built, and anything where you turned a messy customer environment into something reliable. Those map directly onto these rubrics.

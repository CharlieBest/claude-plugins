# interview-prep

Mock interviews that feel like the real thing, scored the same way every time, so you can see whether you're improving.

```
/plugin install interview-prep@charliebest-plugins
/mock-interview fde mid "AI lab"
/mock-interview platform senior
/interview-progress
```

| Piece | What it does |
|---|---|
| **interviewer** subagent | Gives a deliberately underspecified scenario, answers clarifying questions with consistent made-up details, probes ("the security team says no, so now what?"), plays the customer in FDE loops, uses a **hint ladder** and notes hints used, and keeps time. Stays in character until you're done |
| **Rubrics** (`skills/interview-prep/rubrics/`) | Four weighted rubrics with 1–4 level descriptions: **FDE** (discovery, solutioning, AI judgement, shipping, stakeholder comms, ownership, live debugging), **platform** (developer experience, infrastructure, delivery, reliability, security, cost, comms), **system design**, **coding** |
| `scripts/scorecard.py` | Weighted score, verdict (a score of 1 on any dimension caps it at "leaning no hire"), the two weakest dimensions with the exact next-level descriptor, and saved history with trends per dimension |
| **interview-prep** skill | What each loop really tests, answer frameworks, how to practise, and a question bank of 30+ scenarios (FDE cases like a hallucinating hotel bot or a stalled pilot, platform cases like an MSP config-as-code platform, system design and practical coding) |

```
$ scorecard.py history --rubric fde
## fde: 5 sessions, 2.41 → 3.12 (Hire)
  ↑ Customer discovery                       3.33 (+1.00)
  → AI/LLM judgement                         2.67 (+0.17)
  Practise next: AI/LLM judgement, Pragmatism and shipping
```
Every score needs evidence: the interviewer has to quote what you said or did. Standard library only, and history stays local in `~/.interview-prep/`.

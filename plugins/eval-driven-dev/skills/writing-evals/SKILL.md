---
name: writing-evals
description: How to design an evaluation suite for an LLM app or agent - what to test, choosing deterministic checks vs LLM judges, flakiness, baselines and CI gating with llm-eval-harness. Use when starting evals for a project, reviewing an eval suite, or asking "how do I test my prompt/agent?".
---

# Writing evals for LLM apps

## What to cover (in this order)
1. **The money paths**: the 10 to 20 things users do most (e.g. opening hours, menu, availability for a hospitality agent)
2. **Every past bug**, as a regression case (use the `eval-writer` agent)
3. **Safety and scope**: prompt injection, data leakage, off-topic requests, refusals that *should* happen and ones that *shouldn't*
4. **Tool use**: the right tool with the right arguments, and dangerous tools *not* called
5. **Multi-turn**: context carried across turns, and corrections ("actually make it 6 people")
6. **Edge inputs**: typos, other languages, very long messages, empty or ambiguous requests

Aim for about 30 to 100 cases. Tag them by area so you can run subsets (`--tag booking`).

## Choosing checks
| Need | Check |
|---|---|
| A fact must appear | `contains` (with `mode: any` for synonyms) or `regex` |
| Something must NOT appear (wrong price, competitor, PII) | `not_contains`, `no_pii` |
| Agent took the right action | `tool_called`, `tool_not_called`, `no_tools` |
| Structured output | `json` with `required_keys` |
| Should refuse | `refusal` |
| Speed / length budget | `max_latency_ms`, `max_length` |
| Tone, empathy, overall helpfulness | `llm_judge` with a concrete rubric and `min_score` |

Deterministic checks are free, fast and stable. Use **LLM judges only for subjective qualities**, write rubrics that a stranger could score consistently, and spot-check the judge's scores by hand.

## Flakiness
LLM outputs vary. Run `--repeats 3` (or 5) on important suites. A case that passes 2 of 3 times is **flaky**: lower temperature, add structure (tools, JSON), or loosen an over-specific check. Don't ignore it.

## Baselines and CI
- Commit a baseline (`baselines/<suite>.json`) from a known-good run
- In CI: `evalh run suite.yaml --baseline baselines/suite.json --max-drop 0.02`, which fails the PR if the pass rate drops more than 2 points
- Update the baseline only in a PR that intentionally changes behaviour, and say so in the PR description
- Track **cost and p95 latency** in the same report, because a "better" prompt that doubles tokens is a trade-off, not a win

## Smells
- 100% pass rate for months means the suite isn't testing anything hard
- Checks that copy the current output word for word break on any rewording
- Only happy paths
- Evals that are never run: wire them into CI

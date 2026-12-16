---
description: Run the project's LLM eval suite against its baseline and explain any regressions
argument-hint: "[suite.yaml] [--repeats N] [--tag TAG]"
allowed-tools: Bash(evalh:*), Bash(which:*), Bash(git diff:*), Bash(git status:*), Bash(ls:*), Read, Glob, Grep
---

Run the evals for this project with [llm-eval-harness](https://github.com/CharlieBest/llm-eval-harness) (`evalh`).

1. `which evalh`. If it's missing, tell the user: `pip install git+https://github.com/CharlieBest/llm-eval-harness` and stop.
2. Find the suite: the argument if given, else `suites/*.yaml`, `evals/*.yaml` or `*.eval.yaml`. If there are several, run the one matching the changed area, or ask.
3. Find the baseline: `baselines/<suite-name>.json` if present.
4. Run:
   ```
   evalh run <suite> --out .eval-results [--baseline baselines/<name>.json --max-drop 0.02] [--repeats N] [--tag TAG]
   ```
   If the target (e.g. the agent's local server) isn't reachable, say how to start it (from the README or the suite's comments) and stop.
5. Read `.eval-results/latest.json` and report briefly:
   - pass rate vs baseline, and **regressions** first
   - for each failing or regressed case: input, expected (the checks), actual output, and the **likely cause**, judged from `git diff` of the prompts, tools or code changed in this branch
   - flaky cases (pass sometimes) as a separate item. These need a more robust check or a deterministic setting, not a prompt tweak
   - cost and p95 latency deltas, if notable
6. Suggest the smallest fix. **Never** edit a check just to make it pass unless the expected behaviour has genuinely changed. If it has, say so explicitly.
7. Only update the baseline (`cp .eval-results/latest.json baselines/<name>.json`) when the user confirms the new behaviour is the intended one.

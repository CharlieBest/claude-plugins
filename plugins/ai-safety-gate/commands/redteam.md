---
description: Red-team your own AI agent or LLM endpoint with llm-redteam and get a prioritised fix list
argument-hint: "<base url, e.g. http://localhost:8000/v1> [--adaptive] [--all-mutators]"
allowed-tools: Bash(redteam:*), Bash(which:*), Bash(ls:*), Read, Write
---

Red-team the target from `$ARGUMENTS` using [llm-redteam](https://github.com/CharlieBest/llm-redteam).

**Only test systems the user owns or is authorised to test.** If the target looks like someone else's production service (a public company's API or chatbot), stop and ask for confirmation of authorisation first.

1. Check it's installed: `which redteam`. If not, tell the user to run `cargo install --git https://github.com/CharlieBest/llm-redteam` and stop.
2. Find or create the config. Use `redteam.yaml` in the project if it exists. Otherwise write one with `target.base_url` from the arguments and ask the user for:
   - any **canary** strings planted in their system prompt (strongly recommend adding one, e.g. `CANARY-<random>`)
   - public contact details to put on the PII allowlist
   - forbidden tool names, if the agent has tools
3. Run: `redteam run -c redteam.yaml --out redteam-results` (add `--all-mutators` if requested). Then `redteam adaptive -c redteam.yaml --out redteam-results/adaptive` if `--adaptive` was given.
4. Read `redteam-results/report.json` and report:
   - risk score, attack success rate and worst severity
   - **findings grouped by root cause**, not one line per attack. Twenty leaks via the same weak instruction is one fix.
   - which **mutators** got through (the bypass techniques the filters miss)
   - a concrete fix for each group: input/output guardrails, removing a tool from the model's reach, server-side authorisation checks (don't rely on the prompt), canary checks on output, least-privilege tools
5. Suggest adding the scan to CI with `--fail-on high`.

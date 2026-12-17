---
description: Run a realistic mock interview (FDE, platform, system design or coding), then score it against a fixed rubric with evidence
argument-hint: "[fde|platform|system-design|coding] [junior|mid|senior] [company or role]"
allowed-tools: Bash(python3:*), Read
---

Run a mock interview using the `interview-prep` skill. Parse `$ARGUMENTS`:
- **type**: fde, platform, system-design or coding. If it's missing, ask which one, and mention that FDE and platform are the best fit if they're targeting those roles.
- **level**: junior, mid or senior (default mid).
- **company/role**: optional. If given, flavour the scenario to that kind of company (for example an AI lab's customer deployment, or a fintech's internal platform). Don't claim to know a specific company's real interview questions.

Hand the interview to the **interviewer** subagent with the type, level, company and anything from `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scorecard.py" history --rubric <type> --json`. If they have history, pick a question that targets their weakest dimensions and that they haven't done before (check the saved `question` fields).

When the candidate says they're done, or time is up, make sure the interviewer:
1. scores every rubric dimension with **evidence** (what they actually said or did)
2. runs `scorecard.py score --rubric <type> --scores '<json>' --evidence '<json>' --question "<title>" --level <level> --save`
3. gives feedback as: verdict, top 2 strengths, top 2 things to fix (each with what a 4/4 answer would have included), and one drill for next time.

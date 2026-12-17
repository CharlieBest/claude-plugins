---
description: Show mock interview progress across sessions - scores per dimension, trends, and what to practise next
argument-hint: "[fde|platform|system-design|coding]"
allowed-tools: Bash(python3:*)
---

Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scorecard.py" history --json`, adding `--rubric <type>` if the user named one (`$ARGUMENTS`).

Summarise in 6 lines or fewer: sessions done, first versus latest score and verdict, the dimensions that improved, the ones that didn't, and a concrete plan for the next 3 sessions (which interview type and which weak dimension each one targets). If there's no history, suggest starting with `/mock-interview fde` or `/mock-interview platform`.

# CharlieBest plugins for Claude Code

A plugin marketplace with **5 plugins and skill packs** for MSP engineers, hospitality businesses and AI engineering.

```
/plugin marketplace add CharlieBest/claude-plugins
/plugin install fortigate-toolkit@charliebest-plugins
```

| Plugin | Type | What you get |
|---|---|---|
| [**fortigate-toolkit**](plugins/fortigate-toolkit) | MCP + commands + agent + skill | Read-only FortiGate access via [`fortigate-mcp`](https://github.com/CharlieBest/fortigate-mcp). `/fw-audit` gives a prioritised security audit, `/why-blocked` explains which rule decides a flow and checks routes, tunnels and logs, the **firewall-reviewer** agent catches shadowed/over-broad rules and missing rollback, and the **fortios-change-plan** skill writes pre-checks, exact CLI, verification and rollback |
| [**msp-skills**](plugins/msp-skills) | Skills | **M365 starters and leavers** (correct-order checklists, plus Graph and Exchange Online PowerShell with dry-run and tenant confirmation), **HaloPSA triage** (impact × urgency priority matrix with hospitality rules, major-incident grouping, first responses), **client-friendly incident reports** (client and internal versions, UK GDPR prompt), **NinjaOne patch summaries** (script: compliance %, failed criticals, repeated KB failures, pending reboots, stale devices) |
| [**ai-safety-gate**](plugins/ai-safety-gate) | Hooks + command | A `UserPromptSubmit` hook **blocks secrets** (API keys, private keys, passwords in URLs) and warns or blocks on **personal data** (email, UK mobile, Luhn-checked cards, NI numbers), optionally using [`pii-shield`](https://github.com/CharlieBest/pii-shield). A `PreToolUse` hook **refuses `git commit`/`git push` when the diff adds secrets**, naming file:line with values masked. `/redteam` runs [`llm-redteam`](https://github.com/CharlieBest/llm-redteam) and groups findings by root cause |
| [**eval-driven-dev**](plugins/eval-driven-dev) | Command + agent + skill + hook | `/eval` runs [`llm-eval-harness`](https://github.com/CharlieBest/llm-eval-harness) against the baseline and explains regressions using the branch diff. The **eval-writer** agent turns bug reports into failing-first YAML cases. The **writing-evals** skill covers suite design. A hook reminds Claude to run evals after editing prompts, agents or tools |
| [**hospitality-ops**](plugins/hospitality-ops) | Skills + scripts | **UK 14-allergen matrix** (recipes plus spec sheets, expands sub-recipes, separates contains from may-contain, **refuses unknown ingredients**, print-ready HTML), **rota planner** (fills shifts fairly and checks Working Time Regulations: 11 h/12 h rest, breaks, under-18 limits, weekly rest, labour cost), **supplier price comparison** (parses "12 x 1L", "6x2.5kg" and "24 x 330ml" into £/L, £/kg or £/each, with savings per year), **guest complaint replies** (escalates allergy, injury and legal issues; keeps public replies safe) |

## Design principles
- **Read-only and fail-safe by default.** The FortiGate tools can't change config. Hooks never break your session on bad input. The allergen builder treats unknown as an error, never as "none".
- **Scripts for maths, the model for judgement.** Allergen rollups, WTR rules, unit prices and patch compliance are deterministic, tested Python (standard library only), and Claude explains and advises on top.
- **Composable.** The plugins wrap the standalone tools in this portfolio (`fortigate-mcp`, `pii-shield`, `llm-redteam`, `llm-eval-harness`), so each works without Claude too.

## Development
```bash
claude plugin validate plugins/<name>      # every plugin and the marketplace pass validation
python3 -m pytest -q tests/                # 25 tests: scripts + hooks run exactly as Claude Code runs them
```
Hook tests feed real hook JSON on stdin, including temporary git repos with staged secrets, `git commit -a`, and `.gitleaksignore`.

MIT licence. Allergen and Working Time outputs support a business's own processes; they're not legal advice. Always verify against supplier specs and your own HR policies.

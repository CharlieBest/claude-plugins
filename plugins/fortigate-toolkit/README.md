# fortigate-toolkit

Claude Code plugin for FortiGate firewalls. It's **read-only**: Claude can inspect and advise, never change.

| Component | What it does |
|---|---|
| MCP server `fortigate` | Bundles [`fortigate-mcp`](https://github.com/CharlieBest/fortigate-mcp): 11 read-only tools for system status, policies, traffic matching, audits, VPN, SD-WAN and logs |
| `/fortigate-toolkit:fw-audit [device]` | Full security audit with a prioritised fix list |
| `/fortigate-toolkit:why-blocked <src> <dst> <port>` | "Is this allowed, and which rule decides it?" Checks routes, tunnels and logs too |
| Agent `firewall-reviewer` | Reviews a proposed change for shadowing, over-broad rules, exposure and missing rollback |
| Skill `fortios-change-plan` | Turns a request into a change plan: pre-checks, exact CLI, verification, rollback |

## Install
```bash
cargo install --git https://github.com/CharlieBest/fortigate-mcp
```
Then in Claude Code:
```
/plugin marketplace add CharlieBest/claude-plugins
/plugin install fortigate-toolkit@charliebest-plugins
```
When enabled, the plugin asks for your `fortigate-mcp.yaml`. Leave it empty to try the built-in demo firewall. API tokens go in environment variables, never in the file. See the fortigate-mcp README for creating a **read-only** REST API admin.

## Try it
```
/fortigate-toolkit:fw-audit demo
/fortigate-toolkit:why-blocked 10.50.0.12 192.168.30.11 554
Write a change plan to let 10.50.0.0/24 over hotel-vpn reach NVR 192.168.30.12 on HTTPS, ref CHG1042
```

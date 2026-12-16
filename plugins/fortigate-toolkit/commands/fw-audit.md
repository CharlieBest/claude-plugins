---
description: Security audit of a FortiGate - risky rules, exposed services, admin access, VPN and SD-WAN health - with a prioritised fix list
argument-hint: "[device name]"
allowed-tools: mcp__plugin_fortigate-toolkit_fortigate__list_devices, mcp__plugin_fortigate-toolkit_fortigate__audit_policies, mcp__plugin_fortigate-toolkit_fortigate__get_system_status, mcp__plugin_fortigate-toolkit_fortigate__list_interfaces, mcp__plugin_fortigate-toolkit_fortigate__get_ipsec_tunnels, mcp__plugin_fortigate-toolkit_fortigate__get_sdwan_health, mcp__plugin_fortigate-toolkit_fortigate__get_logs, mcp__plugin_fortigate-toolkit_fortigate__list_firewall_policies
---

Audit the FortiGate `$ARGUMENTS` (if empty, call `list_devices` and audit each device; if there are more than 3, ask which ones first).

For each device:

1. `get_system_status`: note model and FortiOS version. Flag versions you know are out of support or affected by well-known critical advisories, but say you are not certain and recommend checking the Fortinet PSIRT site.
2. `audit_policies`: the main findings.
3. `get_ipsec_tunnels` and `get_sdwan_health`: tunnels that are down, SD-WAN members missing their SLA (high latency, jitter or packet loss).
4. `get_logs` with type `event/system` and filter `login failed`: brute-force attempts against admin.

Then write the report in this shape:

```
## <hostname> (<model>, FortiOS <version>)
Risk: Critical | High | Medium | Low   (the worst finding)

### Fix first
1. [CRITICAL] <what> - policy <id> "<name>" - why it matters in one line - the fix
...
### Also worth doing
- ...
### Healthy
- <things checked that are fine>
```

Rules:
- Order fixes by real risk, not by count. Anything reachable from the internet comes first.
- For each fix, give the exact change a human should make. If they want the CLI, follow the `fortios-change-plan` skill.
- This toolkit is read-only. Never claim you changed anything.
- Hide serial numbers and public IPs if the user says the report is going to a client.

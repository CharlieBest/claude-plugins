---
name: fortios-change-plan
description: Write a FortiGate/FortiOS change plan with exact CLI, pre-checks, verification and rollback. Use when asked to add, change or remove firewall policies, address objects, VIPs, VLANs, static routes, SD-WAN rules or IPsec VPNs on a FortiGate, or to turn a request into CLI.
---

# FortiOS change plan

Turn a requested firewall change into a plan an engineer can paste and roll back safely. FortiOS CLI applies each `end` immediately, with no commit, so the plan must be ordered and reversible.

## Before writing

Collect, and ask once for anything missing:
- Device (hostname/model), FortiOS version, VDOM (`root` if not multi-VDOM)
- The business reason and ticket/change reference
- Exact sources, destinations, ports and interfaces. Push back on "any".
- Change window and who approves

If the fortigate-toolkit MCP tools are available, check the live config first (`list_firewall_policies`, `list_interfaces`, `find_policy_for_traffic`) so the plan uses real object names and the right policy position.

## Plan structure

Use [templates/change-plan.md](templates/change-plan.md). Every plan has:

1. **Summary**: what, why, the reference, and the risk level
2. **Pre-checks**: CLI to confirm the current state and take a backup
3. **Implementation**: CLI in dependency order: address objects → groups → services → VIP → policy → move
4. **Verification**: how to prove it works, and that nothing else broke
5. **Rollback**: exact CLI to undo it, in reverse order

## CLI rules

See [reference/cli-cheatsheet.md](reference/cli-cheatsheet.md) for syntax. Key rules:
- Back up first: `execute backup config flash <ref>` (or tftp/ftp/usb)
- Use `edit 0` for a new policy so FortiOS assigns the next ID, then `show firewall policy` to read it back. The rollback needs that ID.
- Place the new policy with `move <id> before <id>` above any broader rule that would shadow it
- Always set `set logtraffic all`, `set comments "<ref> <reason> <date>"` and a clear `set name`
- Name objects consistently: `HOST_<name>`, `NET_<name>`, `GRP_<name>`, `SVC_<name>`
- Never use `srcaddr all` + `dstaddr all` + `service ALL` on an accept policy
- Changing VPN phase1/phase2 drops the tunnel. Say so and schedule it.
- For multi-VDOM, wrap the CLI in `config vdom` / `edit <vdom>` ... `end`

## Risk level

- **Low**: new narrow policy, object additions
- **Medium**: modifying an existing policy in use, NAT changes, route changes
- **High**: anything inbound from the internet, VPN changes, SD-WAN rule changes, HA changes, anything touching admin access

High-risk plans need a second reviewer. Suggest running the `firewall-reviewer` agent on the plan.

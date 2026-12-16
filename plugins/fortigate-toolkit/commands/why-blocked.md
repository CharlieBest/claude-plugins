---
description: Explain whether traffic is allowed through a FortiGate, which policy decides it, and what to change
argument-hint: "<src ip> <dst ip> <port>[/udp] [device]"
allowed-tools: mcp__plugin_fortigate-toolkit_fortigate__list_devices, mcp__plugin_fortigate-toolkit_fortigate__find_policy_for_traffic, mcp__plugin_fortigate-toolkit_fortigate__list_interfaces, mcp__plugin_fortigate-toolkit_fortigate__get_routing_table, mcp__plugin_fortigate-toolkit_fortigate__get_ipsec_tunnels, mcp__plugin_fortigate-toolkit_fortigate__get_logs, mcp__plugin_fortigate-toolkit_fortigate__list_firewall_policies
---

The user asked: `$ARGUMENTS`

Work out whether this traffic is allowed and why. Parse source IP, destination IP, port and protocol (default tcp) from the request. If anything essential is missing, ask once.

Steps:

1. If there's no device, call `list_devices`. Use the only one, or ask.
2. Work out the likely ingress and egress interfaces: `list_interfaces` for local subnets, and `get_routing_table` for where the destination routes (a VPN tunnel, wan1, a VLAN).
3. `find_policy_for_traffic` with those interfaces.
4. If the destination routes over a VPN, check `get_ipsec_tunnels`. A down tunnel blocks traffic whatever the policy says.
5. `get_logs` type `traffic/forward`, filtered by the destination IP, to confirm with real hits if there are any.

Answer in this order:

**Verdict**: Allowed / Blocked / Allowed by policy but tunnel down / Unclear.
**Decided by**: policy `<id>` "<name>" (or implicit deny), with srcintf → dstintf, addresses, service.
**Evidence**: the route, the tunnel state, and matching log lines.
**Fix** (if blocked and it should be allowed): the narrowest change. Suggest a new policy above the blocking one, with specific addresses and service, logging on, and no `all`/`ALL`. Mention any uncertain earlier policies (address groups or FQDNs) the tool couldn't resolve.

Never suggest an any/any rule as the fix.

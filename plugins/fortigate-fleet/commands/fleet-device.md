---
description: Deep-dive one FortiGate - audit, drift, firmware and (if configured) live status
argument-hint: "<device name>"
allowed-tools: mcp__plugin_fortigate-fleet_fleet__fleet_audit, mcp__plugin_fortigate-fleet_fleet__drift_report, mcp__plugin_fortigate-fleet_fleet__firmware_report, mcp__plugin_fortigate-fleet_fleet__live_status, mcp__plugin_fortigate-fleet_fleet__record_audit
---
Review FortiGate "$ARGUMENTS": `fleet_audit`, `drift_report` and `firmware_report` for that device, plus `live_status` if it has live access set up.
Write a change plan for the fixes (use the fortigate-toolkit `fortios-change-plan` skill if it's installed): grouped CLI, risk, rollback, and best time for a hospitality site (avoid service hours).
Then ask if I want it recorded as audited today (`record_audit`).

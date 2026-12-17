---
description: Patch compliance per client (for QBRs or the monthly patch review)
argument-hint: "[client]"
allowed-tools: mcp__plugin_ninjaone_ninja__patch_compliance
---
Run `patch_compliance` for "$ARGUMENTS" (empty = all). Show a table (client | devices | compliant % | behind | failed installs | worst devices), worst first.
Then 3 actions for the lowest-scoring client. Under 90% compliant is amber, under 75% is red.
Use the msp-skills **ninjaone-patch-summary** skill style if the user wants a client-facing version.

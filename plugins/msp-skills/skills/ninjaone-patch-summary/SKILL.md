---
name: ninjaone-patch-summary
description: Summarise a NinjaOne (NinjaRMM) patch or device report export into a per-client patch compliance summary - failed critical updates, pending reboots, stale/offline devices - and a client-friendly monthly update. Use when given a NinjaOne CSV export or asked for patch compliance, patching report or monthly patch summary.
---

# NinjaOne patch summary

## 1. Run the summariser

Export the patch report from NinjaOne as CSV (Reports, or the patch management view → Export). Then:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/ninjaone-patch-summary/scripts/summarise_patches.py <export.csv> [--org "Client name"] [--stale-days 30] [--json]
```

The script matches column names flexibly (`Device`/`Device Name`, `Organization`/`Organisation`/`Client`, `Patch`/`KB`/`Title`, `Severity`/`Classification`, `Status`/`State`, `Last Contact`/`Last Online`, `Reboot`). If it can't find a column, it says which. Map it yourself, or ask the user.

## 2. Interpret

Per organisation, report:
- **Compliance %**: devices with no outstanding critical or security updates ÷ devices
- **Failed critical/security patches**: the devices and KBs. These are the priority
- **Pending reboot**: patches installed but not active until the device restarts
- **Stale devices**: not seen for more than `--stale-days`. They aren't patching at all and may be lost, broken or out of use
- Repeated failures of the same KB across devices usually means one shared cause (disk space, a servicing stack update, a bad patch). Say so.

## 3. Write two outputs

**Engineer action list**, sorted by risk:
```
[Client] DEVICE-01: KB5034441 failed x3 (Security) -> check WinRE partition size
[Client] TILL-02: pending reboot 9 days -> schedule restart outside trading hours
```

**Client update** (short, plain English):
> This month 47 of 50 devices (94%) are fully up to date. Two laptops need a restart, which we'll schedule overnight, and one office PC hasn't been switched on since 2 November. Can you let us know if it's still in use?

For hospitality clients, never schedule reboots of **tills, EPOS or kitchen screens** during trading hours. Suggest after close.

---
description: Audit a homelab - lint Docker Compose stacks for security and reliability problems and check backups are recent and complete
argument-hint: "[compose dir or files] [backup dir]"
allowed-tools: Bash(python3:*), Bash(find:*), Bash(ls:*), Bash(docker ps:*), Bash(docker compose ls:*), Read, Glob
---

1. **Find the stacks.** Use the paths in `$ARGUMENTS`, or search the current directory (and `/opt`, `~/docker`, `~/stacks` if they exist) for `docker-compose.y*ml` and `compose.y*ml`. If Docker is available, `docker compose ls` shows where running stacks came from.
2. **Lint them:** `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/compose_lint.py" <files> --json --fail-on never`.
3. **Check backups** if a backup directory was given or is obvious (e.g. `/mnt/pve/*/dump`, `/var/lib/vz/dump`, a NAS mount):
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/backup_check.py" <dir> --json [--expect-vmids ...]`. To get expected VMIDs, ask, or use `qm list` / `pct list` if they're available.
4. Report, worst first:

```
Homelab audit: <n> stacks, <n> services, backups <ok/total>

Fix first (exposed or data at risk)
1. <stack>/<service>: <problem> → <exact change, as a compose snippet>
Worth doing
- ...
Backups
- <set>: OK / STALE / MISSING ...
```

5. Group repeated findings ("12 services have no healthcheck") instead of listing each one. Offer to apply the fixes; show the diff and wait for a yes before editing any compose file. Never restart containers without asking.

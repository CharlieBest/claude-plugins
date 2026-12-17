---
name: homelab-backups
description: Backups for a homelab done properly - 3-2-1 plan, Proxmox vzdump and Proxmox Backup Server jobs and retention, Docker volume and database dumps, restic/borg offsite copies, and verifying backups with backup_check.py and test restores. Use when setting up or checking backups, retention, offsite copies, or after asking "are my backups working?".
---

# Homelab backups

**A backup you haven't restored is a hope, not a backup.** Every plan ends with a scheduled check and a test restore.

## The plan (3-2-1)
- **3 copies:** the live data, a local backup, and an offsite copy.
- **2 different media or systems:** for example a Proxmox host disk plus a NAS or PBS.
- **1 offsite**, ideally immutable or append-only (restic to Backblaze B2 / S3 with object lock, borg to a remote with append-only keys, or PBS sync to a second site). This is what survives ransomware.

Ask the user what's irreplaceable (photos, documents, password vault, Home Assistant config) versus re-creatable (media libraries, containers). Only the irreplaceable data needs the full 3-2-1.

## Proxmox
- Set the job in Datacenter → Backup: snapshot mode, zstd compression, and a schedule such as `02:00`.
- Retention: `keep-daily=7,keep-weekly=4,keep-monthly=6`. Make sure "notification on failure" goes somewhere you'll see it.
- Manual: `vzdump 101 --storage <backup-storage> --mode snapshot --compress zstd`
- **Proxmox Backup Server** gives deduplication, incremental backups, verification jobs and encryption. Schedule a *verify* job and a *prune/GC* job, and keep the encryption key **outside** the cluster.
- Restore test: `qmrestore <file> 999 --storage <storage> --unique 1`, boot it with the network disconnected, check it, then delete it.

## Docker data
- Don't back up live database files by copying them. Dump them:
  `docker compose exec -T db pg_dump -U app app | zstd > /srv/backups/app-$(date +%F).sql.zst`
  (MySQL/MariaDB: `mariadb-dump --single-transaction`; SQLite: `sqlite3 db.sqlite ".backup '/backup/db.sqlite'"`.)
- For volumes, stop the stack or snapshot the filesystem, then back up the volume path, along with `compose.yaml` and `.env` (stored encrypted).
- Offsite with restic:
  ```bash
  restic -r s3:s3.<region>.backblazeb2.com/<bucket> backup /srv --exclude-caches
  restic forget --keep-daily 7 --keep-weekly 4 --keep-monthly 12 --prune
  restic check --read-data-subset=5%
  ```

## Verify automatically
```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/backup_check.py" /mnt/pve/backups/dump --expect-vmids 100,101,110 --max-age-hours 26
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/backup_check.py" /srv/backups --pattern '*.sql.zst' --min-size-mb 0.1
```
It exits with code 1 on any STALE, TOO SMALL, SHRANK or MISSING result, so run it from cron and alert on failure (for example ntfy, Healthchecks.io, or Uptime Kuma push monitors). **SHRANK** (much smaller than last time) usually means a backup that silently failed partway.

## Test restores
Schedule a test restore every quarter, and write down how long it took. That time is your real recovery time.

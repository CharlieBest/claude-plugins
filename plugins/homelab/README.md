# homelab

A skill pack for self-hosters: **Proxmox, Docker Compose behind Traefik, Tailscale and backups**, plus two tested scripts that catch the mistakes that actually bite.

```
/plugin install homelab@charliebest-plugins
/homelab-audit ~/stacks /mnt/pve/backups/dump
/new-service vaultwarden vault
```

| Piece | What you get |
|---|---|
| **proxmox** skill | VM vs LXC, unprivileged LXCs with Docker nesting, cloud-init templates (build once, `qm clone` forever), VLAN-aware bridges, disk/GPU passthrough, safe `full-upgrade` |
| **docker-stacks** skill + templates | Rules for every service (pinned, healthchecked, no published ports, secrets in `.env`), plus a **Traefik v3 template** with a Docker socket proxy, HTTP→HTTPS, Let's Encrypt over the Cloudflare DNS challenge, and a LAN/Tailscale-only dashboard. Includes an app template with a private database network |
| **tailscale** skill | Subnet routers (including inside a Proxmox LXC), exit nodes, a least-privilege policy with `grants` and SSH `check`, `serve` vs `funnel`, the Docker sidecar pattern |
| **homelab-backups** skill | A 3-2-1 plan, vzdump/PBS retention and verify jobs, proper DB dumps rather than copying live files, restic offsite, test restores |
| `/homelab-audit` | Finds your stacks, lints them, checks backups, then reports worst-first with compose snippets |
| `/new-service` | Adds an app as a pinned, healthchecked stack behind Traefik with TLS and auth, and lints it before showing you |

## Scripts
**`compose_lint.py`** (exit code 1 on high findings, so it works in CI or a git hook):

| Rule | Catches |
|---|---|
| HL001 | `:latest` or untagged images |
| HL002/3 | No restart policy, no healthcheck |
| HL004 | `privileged`, `SYS_ADMIN`/`ALL` capabilities |
| HL005 | Docker socket mounted into apps (read-write is high; a socket proxy is exempt), host `/` or `/etc` mounted |
| HL006 | Database ports (Postgres, MySQL, Redis, Mongo…) or the Docker API published on all interfaces |
| HL007 | Passwords, tokens and keys written inline instead of `${VAR}` / `_FILE` |
| HL008 | Databases with no volume (data lost on recreate) |
| HL009 | `network_mode: host` |
| HL010/11 | Traefik routers on plain HTTP, admin routers without auth, `api.insecure` |

**`backup_check.py`** understands Proxmox `vzdump-qemu-101-…` names and groups them per guest. It flags **STALE**, **TOO SMALL**, **SHRANK** (much smaller than last time, the classic sign of a silent partial failure) and **MISSING** (an expected VMID with no backups). Exit code 1 on failure, for cron, Healthchecks.io or Uptime Kuma.

```
$ backup_check.py /mnt/pve/backups/dump --expect-vmids 100,101,110
1/3 backup sets OK
FAIL CT 110        newest 2026-12-10 02:00 (172.0 h ago, 812.4 MB), 7 kept
     - STALE: newest backup is 172 h old (limit 26 h)
FAIL VMID 101
     - MISSING: no backups at all for this guest
OK   VM 100        newest 2026-12-17 02:00 (8.1 h ago, 4210.7 MB), 7 kept
```
Standard library only. The compose linter uses PyYAML if it's installed, otherwise `docker compose config`.

---
description: Add a self-hosted service to the homelab as a pinned, healthchecked Compose stack behind Traefik with TLS (and optional auth)
argument-hint: "<app name, e.g. vaultwarden> [subdomain]"
allowed-tools: Bash(python3:*), Read, Write, Glob, WebFetch
---

Set up `$ARGUMENTS` following the `docker-stacks` skill.

1. Find the existing Traefik setup (its network name, entrypoint names, certresolver name and domain) in the user's compose files. If there's none, offer the template from the skill first.
2. Check the app's official docs or image page for the current stable version, required environment, data paths and ports. Pin that exact version. Don't guess image names: say if you couldn't confirm one.
3. Write `<app>/compose.yaml` with:
   - a pinned image, `restart: unless-stopped`, and a healthcheck
   - named volumes for data
   - secrets as `${VAR}` placeholders in a `.env.example`
   - no published ports (Traefik reaches it over the shared network)
   - Traefik labels for `https://<subdomain>.<domain>` on websecure with the certresolver, plus an auth middleware for anything admin-like
4. Lint it with `compose_lint.py` and fix every high and medium finding before showing it.
5. Tell the user the exact commands to start it (`docker compose up -d`, then `docker compose ps`), what to put in `.env`, and how to add its volume to backups. Don't start it yourself unless they ask.

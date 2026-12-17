---
name: docker-stacks
description: Production-style Docker Compose for homelabs - pinned images, healthchecks, secrets in .env, named volumes, Traefik v3 reverse proxy with Let's Encrypt (DNS challenge), a Docker socket proxy and auth middleware. Use when writing or reviewing a docker-compose/compose.yaml, putting a service behind Traefik, getting HTTPS certificates, or exposing a self-hosted app.
---

# Docker stacks behind Traefik

Start from `templates/traefik-compose.yaml` (Traefik v3, socket proxy, Cloudflare DNS challenge) and `templates/app-compose.yaml` (an app behind it). Lint everything with:
```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/compose_lint.py" compose.yaml
```

## Rules for every service
- **Pin image versions.** `:latest` breaks things on a random `pull`. Update deliberately; Diun or Renovate can tell you when a new version is out.
- Use `restart: unless-stopped` and a **healthcheck**, plus `depends_on: {db: {condition: service_healthy}}`.
- **Don't publish ports**, except Traefik's 80 and 443. Apps join the shared `proxy` network, and databases stay on an internal backend network.
- Keep secrets in `.env` (git-ignored) as `${VAR}`, or in Docker secrets / `*_FILE` variables. Never write them inline.
- Use **named volumes** (or bind mounts under one root such as `/srv/<app>`) for data, and add them to backups.
- Never use `privileged: true` or mount the raw Docker socket into apps. Traefik reads Docker through the socket proxy.
- Run as non-root when the image supports it (`user: "1000:1000"`).

## Traefik essentials (v3)
- Entrypoints: `web` (:80) redirects to `websecure` (:443).
- `providers.docker.exposedByDefault=false`, so only containers with `traefik.enable=true` are routed.
- Certificates: use the **DNS challenge** (works for LAN-only names and wildcards, with no inbound port 80 needed). For Cloudflare, create an API token scoped to *Zone → DNS → Edit* for that one zone, and pass it as `CF_DNS_API_TOKEN`.
- Use the Let's Encrypt **staging** server until it works, then switch, because production rate limits are strict.
- Per app:
  ```yaml
  labels:
    - traefik.enable=true
    - traefik.http.routers.app.rule=Host(`app.example.com`)
    - traefik.http.routers.app.entrypoints=websecure
    - traefik.http.routers.app.tls.certresolver=le
    - traefik.http.services.app.loadbalancer.server.port=8080
  ```
- Admin UIs (Portainer, the Traefik dashboard, *arr apps): add a middleware such as forward-auth (Authelia/Authentik), `basicauth` (hash with `htpasswd -nB`), or an `ipallowlist` for your LAN and Tailscale `100.64.0.0/10`.
- LAN-only services: point DNS (Pi-hole/AdGuard/router) at the Traefik host's LAN IP. The DNS challenge still gets you real certificates.

## Debugging
- `docker compose logs -f traefik`, then look for `router ... not found` or ACME errors.
- 404 from Traefik means a rule or Host mismatch, `traefik.enable` missing, or the container isn't on the `proxy` network.
- 502 means the wrong `loadbalancer.server.port`, or the app isn't listening on `0.0.0.0`.

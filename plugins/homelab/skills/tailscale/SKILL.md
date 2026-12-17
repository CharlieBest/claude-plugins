---
name: tailscale
description: Remote access to a homelab with Tailscale instead of port forwarding - install, subnet routers, exit nodes, MagicDNS, ACLs/grants, tailscale serve and funnel, Tailscale in Docker and on Proxmox LXCs. Use when asked how to reach home services remotely, set up a VPN to the homelab, share a service, or lock down Tailscale access.
---

# Tailscale for the homelab

Aim: **no inbound port forwards** apart from deliberately public services. Everything admin-related is reachable only over the tailnet.

## Install and join
```bash
curl -fsSL https://tailscale.com/install.sh | sh        # read the script first if you prefer
sudo tailscale up --ssh                                  # Tailscale SSH: no keys to manage, governed by policy
```
Use tagged auth keys (`tag:server`) for servers so they aren't tied to your user and don't expire with your login. Turn off key expiry only for tagged infrastructure nodes.

## Subnet router (reach the whole LAN, including printers and the Proxmox UI)
```bash
echo 'net.ipv4.ip_forward = 1' | sudo tee /etc/sysctl.d/99-tailscale.conf
echo 'net.ipv6.conf.all.forwarding = 1' | sudo tee -a /etc/sysctl.d/99-tailscale.conf
sudo sysctl -p /etc/sysctl.d/99-tailscale.conf
sudo tailscale up --advertise-routes=192.168.1.0/24 --ssh
```
Then approve the route in the admin console (Machines → the node → Edit route settings). Avoid using the same subnet as common networks you visit (192.168.0.0/24 and 192.168.1.0/24 clash with hotels and friends' houses). Renumbering the LAN to something like 10.42.0.0/24 saves pain.

**In a Proxmox LXC:** add these lines to `/etc/pve/lxc/<id>.conf`, then restart the container:
```
lxc.cgroup2.devices.allow: c 10:200 rwm
lxc.mount.entry: /dev/net/tun dev/net/tun none bind,create=file
```

## Exit node
`sudo tailscale up --advertise-exit-node` (plus forwarding as above), then approve it in the console. Clients pick it with `tailscale set --exit-node=<name>`.

## Access policy (tailnet policy file)
Start from "only I can reach servers, servers can't initiate to my devices":
```json
{
  "tagOwners": { "tag:server": ["autogroup:admin"] },
  "grants": [
    { "src": ["autogroup:admin"], "dst": ["tag:server"], "ip": ["*"] },
    { "src": ["autogroup:member"], "dst": ["tag:server"], "ip": ["tcp:443"] }
  ],
  "ssh": [
    { "action": "check", "src": ["autogroup:admin"], "dst": ["tag:server"], "users": ["autogroup:nonroot", "root"] }
  ]
}
```
Check the syntax against the current Tailscale docs; the policy editor validates it before saving. Use `"action": "check"` for SSH so root access needs a fresh login.

## Serve and Funnel
- `tailscale serve --bg 3000` gives a tailnet-only HTTPS URL (`https://host.tailnet-name.ts.net`) with a real certificate. It's good for one-off apps without Traefik.
- `tailscale funnel` exposes a service to the **public internet**. Only use it for things meant to be public, put auth in front, and remember that the hostname appears in public certificate logs.

## Tailscale in Docker (sidecar per stack)
```yaml
  ts:
    image: tailscale/tailscale:stable   # or pin a version
    hostname: wiki
    environment:
      TS_AUTHKEY: ${TS_AUTHKEY}        # tagged, reusable or ephemeral
      TS_STATE_DIR: /var/lib/tailscale
      TS_EXTRA_ARGS: --advertise-tags=tag:server
    volumes: [ts-state:/var/lib/tailscale]
    devices: [/dev/net/tun:/dev/net/tun]
    cap_add: [NET_ADMIN]
    restart: unless-stopped
  app:
    network_mode: service:ts           # the app shares the sidecar's tailnet IP
```

## Troubleshooting
`tailscale status`, `tailscale ping <node>` (shows whether the connection is direct or relayed over DERP), and `tailscale netcheck`. If you can reach a subnet route from one client but not another, check the route is approved, then check `--accept-routes` on Linux clients.

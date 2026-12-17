# fortigate-fleet

The whole FortiGate estate at once: `/fleet-report` covers firmware, a security audit of every config, drift from your golden template, and overdue audits.

```
hickorys-chester-fw01  6.4.9  score 4    2 critical: http admin on WAN, EPOS-remote allows ALL from internet
tattu-dxb-fw01         7.4.4  behind patch, SSL-VPN exposed
tattu-mcr-fw01         7.4.8  on target, 0 drift
```

## How it gets configs
1. **Backups** (default): the `.conf` files you download from FortiGate Cloud or from scheduled backups. Nothing touches the device.
2. **Live** (optional, per device): FortiOS REST with a **read-only** API admin token. `live_status` gets firmware, serial and licences, and `refresh_backup` pulls a fresh config into the backups folder.

The FortiGate Cloud (FortiManagement Cloud) inventory API isn't used yet. It's on the roadmap, so for now point the fleet file at downloaded backups or at devices directly.

## fleet.json
See [examples/fleet.json](examples/fleet.json): devices with client/site/backup (and optionally host + `token_env` + `verify_tls`), `target_firmware` per model, `min_supported`, and your `golden.conf`.

## Golden template rules
```
config system interface
    edit "*"                       # every interface
        set allowaccess !http !telnet   # must NOT contain these
    next
end
config system global
    set timezone {{any}}           # must be set, any value
    set strong-crypto enable       # exact
end
```
Only what's in the template is checked, so start small (your Tattu/Hickory's site-builder baseline is a good source).

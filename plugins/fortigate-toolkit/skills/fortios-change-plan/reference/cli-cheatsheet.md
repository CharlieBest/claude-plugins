# FortiOS CLI cheatsheet (7.x)

## Objects
```
config firewall address
    edit "NET_GUEST"
        set subnet 192.168.20.0 255.255.255.0
    next
    edit "RANGE_NVR"
        set type iprange
        set start-ip 192.168.30.10
        set end-ip 192.168.30.20
    next
    edit "FQDN_M365"
        set type fqdn
        set fqdn "outlook.office365.com"
    next
end
config firewall addrgrp
    edit "GRP_CCTV"
        set member "RANGE_NVR" "HOST_NVR2"
    next
end
config firewall service custom
    edit "SVC_RTSP"
        set tcp-portrange 554
    next
end
```

## Policies
```
config firewall policy
    edit 0                      # 0 = next free ID
        set name "..."
        set srcintf "lan"
        set dstintf "wan1"
        set srcaddr "NET_LAN"
        set dstaddr "all"
        set action accept       # or deny
        set schedule "always"
        set service "HTTPS" "DNS"
        set nat enable
        set utm-status enable
        set av-profile "default"
        set webfilter-profile "default"
        set ips-sensor "default"
        set ssl-ssh-profile "certificate-inspection"
        set logtraffic all
        set comments "CHG1234 reason 2026-12-16"
    next
end
config firewall policy
    move 12 before 5
end
show firewall policy 12
```
Disable instead of deleting when unsure: `edit 12` / `set status disable`.

## VIP / port forward (inbound: high risk)
```
config firewall vip
    edit "VIP_NVR_HTTPS"
        set extip 203.0.113.10
        set mappedip "192.168.30.10"
        set extintf "wan1"
        set portforward enable
        set extport 8443
        set mappedport 443
    next
end
```
Then a policy wan1 → internal with `dstaddr "VIP_NVR_HTTPS"` and a **restricted srcaddr**.

## Static route
```
config router static
    edit 0
        set dst 10.50.0.0 255.255.255.0
        set device "hotel-vpn"
        set comment "..."
    next
end
```

## Troubleshooting
```
diagnose firewall iprope lookup <src> <sport> <dst> <dport> <proto:6|17> <srcintf>
diagnose debug flow filter addr <ip>
diagnose debug flow trace start 20
diagnose debug enable        # ... then: diagnose debug disable / diagnose debug reset
diagnose vpn tunnel list name <tunnel>
get vpn ipsec tunnel summary
diagnose sys sdwan health-check
diagnose sys session filter dst <ip> ; diagnose sys session list
```

## Backup / restore
```
execute backup config flash <comment>
execute revision list config
execute restore config flash <revision-id>   # reboots
```

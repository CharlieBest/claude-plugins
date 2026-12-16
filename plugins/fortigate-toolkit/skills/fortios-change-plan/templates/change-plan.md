# Change plan: <short title>

| | |
|---|---|
| Reference | <ticket / change number> |
| Device | <hostname> (<model>, FortiOS <version>), VDOM <root> |
| Requested by / approved by | <name> / <name> |
| Window | <date, time, expected duration> |
| Risk | Low / Medium / High: <one-line reason> |
| Service impact | <none expected / tunnel drop / brief session reset> |

## Summary
<What is changing and why, in 2–3 sentences a non-engineer can follow.>

## Pre-checks
```
get system status
execute backup config flash <reference>
show firewall policy <related ids>
show firewall address <related objects>
diagnose sys session filter dst <ip>
diagnose sys session list
```
Expected: <what the current state should look like>

## Implementation
```
config firewall address
    edit "HOST_<name>"
        set subnet <ip> 255.255.255.255
        set comment "<reference>"
    next
end

config firewall policy
    edit 0
        set name "<descriptive name>"
        set srcintf "<intf>"
        set dstintf "<intf>"
        set srcaddr "<object>"
        set dstaddr "<object>"
        set action accept
        set schedule "always"
        set service "<service>"
        set logtraffic all
        set comments "<reference> <reason> <date>"
    next
end
```
Read back the new policy ID: `show firewall policy | grep -f "<descriptive name>"` → **ID = ___**
```
config firewall policy
    move <new id> before <id of broader rule>
end
```

## Verification
- [ ] `diagnose firewall iprope lookup <src> <sport> <dst> <dport> <proto> <srcintf>` returns policy <new id>
- [ ] Traffic test from <source>: <what success looks like>
- [ ] `execute log filter field policyid <new id>` then `execute log display` shows accepts
- [ ] Unrelated traffic still works: <spot checks>

## Rollback
Reverse order. Takes about 1 minute.
```
config firewall policy
    delete <new id>
end
config firewall address
    delete "HOST_<name>"
end
```
If anything else goes wrong: `execute restore config flash <reference>` (**reboots the unit**).

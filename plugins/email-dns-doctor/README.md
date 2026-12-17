# email-dns-doctor

`/email-check bigheritage.co.uk` checks SPF, DKIM, DMARC, MX, MTA-STS and TLS-RPT. You get a score, plain-English findings and the **exact records to paste**, including a 3-step DMARC rollout (none → quarantine → reject).

It also catches the things other checkers often miss:
- the SPF **10-DNS-lookup limit**, counted through nested includes, plus void lookups
- multiple SPF or DMARC records (which silently breaks them)
- `+all`
- mail hosted in M365 or Google but missing from SPF
- DKIM not enabled for the custom domain, and 1024-bit keys
- `sp=none`

It also works without Claude:

```bash
python3 server/dnsdoctor.py example.com another.co.uk      # exit code 1 if any domain scores under 60 - good for CI/monitoring
python3 server/dnsdoctor.py example.com --json
```

Lookups use DNS-over-HTTPS (Cloudflare by default, configurable), so no DNS libraries are needed.

---
description: Check a domain's SPF, DKIM and DMARC and get the exact DNS records to fix it
argument-hint: "<domain> [more domains…]"
allowed-tools: mcp__plugin_email-dns-doctor_dns__check_domain, mcp__plugin_email-dns-doctor_dns__compare_domains, mcp__plugin_email-dns-doctor_dns__explain_record
---
Check email security for: $ARGUMENTS

- One domain: `check_domain`. Show the report, then a short **"What to do"** list. Give the exact records in a table (Type | Host | Value) that someone can paste into their DNS host (123-reg, GoDaddy, Cloudflare, IONOS…).
- Several domains: `compare_domains`, then a league table, worst first.
- If the user mentions invoices going to junk or spoofed emails, explain how SPF, DKIM and DMARC fit together in 3 sentences, in plain English.
Never make up a DKIM CNAME target. Tell them where in Microsoft 365 or Google to copy it from.

#!/usr/bin/env python3
"""Email DNS Doctor: SPF / DKIM / DMARC / MX / MTA-STS / TLS-RPT checks with exact fixes.

    python3 dnsdoctor.py example.com          # human report
    python3 dnsdoctor.py example.com --json
    python3 dnsdoctor.py --mcp                # MCP server (used by the Claude Code plugin)

Lookups use DNS-over-HTTPS JSON (Cloudflare by default), so it works from anywhere that has HTTPS."""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import urllib.parse
from dataclasses import asdict, dataclass, field
from typing import Callable

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcp_stdio import Server, ToolError, env, http  # noqa: E402

TYPES = {"A": 1, "CNAME": 5, "MX": 15, "TXT": 16, "AAAA": 28}
PROVIDERS = {  # SPF include -> who it authorises
    "spf.protection.outlook.com": "Microsoft 365", "_spf.google.com": "Google Workspace", "sendgrid.net": "SendGrid",
    "mailgun.org": "Mailgun", "servers.mcsv.net": "Mailchimp", "spf.mandrillapp.com": "Mailchimp Transactional",
    "amazonses.com": "Amazon SES", "zoho.eu": "Zoho", "zoho.com": "Zoho", "spf.messagelabs.com": "Broadcom Email Security",
    "_spf.salesforce.com": "Salesforce", "mail.zendesk.com": "Zendesk", "spf.hubspotemail.net": "HubSpot",
    "_spf.mlsend.com": "MailerLite", "spf.brevo.com": "Brevo", "sendinblue.com": "Brevo", "spf.mimecast.com": "Mimecast",
    "eu._netblocks.mimecast.com": "Mimecast", "_spf.xero.com": "Xero", "spf.opentable.com": "OpenTable",
}
DKIM_SELECTORS = ["selector1", "selector2", "google", "default", "k1", "k2", "s1", "s2", "mxvault", "dkim", "mail", "smtpapi",
                  "mandrill", "zendesk1", "hs1", "hs2", "mte1", "brevo", "sib", "xero", "everlytickey1"]


# ---------------------------------------------------------------------------------------------- DNS
Resolver = Callable[[str, str], list[str]]


def doh_resolver(url: str | None = None) -> Resolver:
    base = url or env("DNS_DOH_URL") or "https://cloudflare-dns.com/dns-query"
    cache: dict[tuple[str, str], list[str]] = {}

    def resolve(name: str, rtype: str) -> list[str]:
        key = (name.lower().rstrip("."), rtype)
        if key in cache:
            return cache[key]
        r = http("GET", f"{base}?name={urllib.parse.quote(key[0])}&type={rtype}", headers={"accept": "application/dns-json"})
        if isinstance(r, str):
            r = json.loads(r)
        if r.get("Status") not in (0, 3):  # 3 = NXDOMAIN
            raise ToolError(f"DNS lookup for {name} {rtype} failed (status {r.get('Status')})")
        out = [a["data"] for a in r.get("Answer") or [] if a.get("type") == TYPES[rtype]]
        if rtype == "TXT":
            out = ["".join(re.findall(r'"((?:[^"\\]|\\.)*)"', d)) or d for d in out]
        cache[key] = out
        return out
    return resolve


# --------------------------------------------------------------------------------------------- model
@dataclass
class Finding:
    level: str  # critical | warn | info | ok
    area: str
    message: str
    fix: str = ""


@dataclass
class Report:
    domain: str
    score: int = 100
    provider: str = "unknown"
    findings: list[Finding] = field(default_factory=list)
    records: dict = field(default_factory=dict)
    recommended: dict = field(default_factory=dict)

    def add(self, level: str, area: str, message: str, fix: str = "", cost: int = 0) -> None:
        self.findings.append(Finding(level, area, message, fix))
        self.score = max(0, self.score - cost)


def tags(record: str) -> dict[str, str]:
    out = {}
    for part in record.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().lower()] = v.strip()
    return out


# ---------------------------------------------------------------------------------------------- SPF
def spf_records(resolve: Resolver, domain: str) -> list[str]:
    return [t for t in resolve(domain, "TXT") if t.lower().startswith("v=spf1")]


def spf_walk(resolve: Resolver, domain: str, seen: set[str] | None = None, depth: int = 0) -> dict:
    """Count DNS lookups the way receivers do (RFC 7208 §4.6.4): include, a, mx, ptr, exists, redirect each cost one."""
    seen = seen if seen is not None else set()
    res = {"lookups": 0, "void": 0, "includes": [], "errors": [], "ptr": False}
    if domain in seen or depth > 10:
        res["errors"].append(f"include loop at {domain}")
        return res
    seen.add(domain)
    recs = spf_records(resolve, domain)
    if not recs:
        res["void"] += 1
        res["errors"].append(f"{domain} has no SPF record")
        return res
    for term in recs[0].split()[1:]:
        t = term.lstrip("+-~?").lower()
        mech, _, arg = t.partition(":")
        if t.startswith("redirect="):
            mech, arg = "redirect", t.split("=", 1)[1]
        if mech in ("include", "redirect"):
            res["lookups"] += 1
            res["includes"].append(arg)
            sub = spf_walk(resolve, arg, seen, depth + 1)
            for k in ("lookups", "void"):
                res[k] += sub[k]
            res["includes"] += sub["includes"]
            res["errors"] += sub["errors"]
            res["ptr"] |= sub["ptr"]
        elif mech.split("/")[0] in ("a", "mx", "exists", "ptr"):
            res["lookups"] += 1
            if mech == "ptr":
                res["ptr"] = True
    return res


def check_spf(resolve: Resolver, domain: str, rep: Report, mx_provider: str) -> None:
    recs = spf_records(resolve, domain)
    rep.records["spf"] = recs
    if not recs:
        rep.add("critical", "SPF", "No SPF record - anyone can send email pretending to be this domain and receivers can't tell.",
                f'Add a TXT record at {domain}: {recommend_spf([], mx_provider)}', 25)
        rep.recommended["spf"] = recommend_spf([], mx_provider)
        return
    if len(recs) > 1:
        rep.add("critical", "SPF", f"{len(recs)} SPF records - that's a permanent error, so receivers treat SPF as broken.",
                "Merge them into ONE TXT record starting v=spf1 (keep every include, one 'all' at the end).", 20)
    rec = recs[0]
    walk = spf_walk(resolve, domain)
    names = sorted({PROVIDERS[i] for i in walk["includes"] if i in PROVIDERS})
    rep.records["spf_authorises"] = names
    if walk["lookups"] > 10:
        rep.add("critical", "SPF", f"SPF needs {walk['lookups']} DNS lookups - the limit is 10, so SPF FAILS for everyone (permerror).",
                "Remove includes for services you no longer use, or move bulk senders (newsletters) to a subdomain like news." + domain, 20)
    elif walk["lookups"] >= 8:
        rep.add("warn", "SPF", f"SPF uses {walk['lookups']}/10 DNS lookups - one more service and it breaks.", "Audit the includes before adding any more.", 3)
    if walk["void"] > 2:
        rep.add("critical", "SPF", f"{walk['void']} includes point at domains with no SPF (void lookups > 2 is a permerror).",
                "Remove includes that no longer resolve: " + ", ".join(e.split()[0] for e in walk["errors"][:5]), 10)
    elif walk["errors"]:
        rep.add("warn", "SPF", "Some includes don't resolve: " + "; ".join(walk["errors"][:4]), "Remove dead includes.", 3)
    if walk["ptr"]:
        rep.add("warn", "SPF", "Uses the 'ptr' mechanism - deprecated, slow, and some receivers ignore it.", "Replace ptr with ip4:/include: entries.", 2)
    last = rec.split()[-1].lower()
    if last in ("+all", "all"):
        rep.add("critical", "SPF", "SPF ends in +all - that authorises the ENTIRE internet to send as this domain.", "Change +all to ~all now (then -all).", 25)
    elif last == "?all":
        rep.add("warn", "SPF", "SPF ends in ?all (neutral) - it doesn't tell receivers to distrust anyone.", "Change ?all to ~all.", 8)
    elif not last.endswith("all") and "redirect=" not in rec.lower():
        rep.add("warn", "SPF", "SPF has no 'all' at the end (defaults to neutral).", "End the record with ~all.", 8)
    if mx_provider == "Microsoft 365" and "spf.protection.outlook.com" not in walk["includes"]:
        rep.add("critical", "SPF", "Mail is hosted in Microsoft 365 but SPF doesn't include it - your own mail can fail SPF.",
                "Add include:spf.protection.outlook.com", 15)
    if mx_provider == "Google Workspace" and "_spf.google.com" not in walk["includes"]:
        rep.add("critical", "SPF", "Mail is hosted in Google Workspace but SPF doesn't include it.", "Add include:_spf.google.com", 15)
    if not any(f.area == "SPF" and f.level in ("critical", "warn") for f in rep.findings):
        rep.add("ok", "SPF", f"SPF is valid ({walk['lookups']}/10 lookups, ends {last})" + (f"; authorises {', '.join(names)}" if names else ""))
    rep.recommended["spf"] = recommend_spf(walk["includes"], mx_provider, rec)


def recommend_spf(includes: list[str], mx_provider: str, current: str = "") -> str:
    keep = [t for t in current.split()[1:] if not t.lower().lstrip("+-~?").endswith("all") and not t.lower().startswith(("ptr", "+ptr", "redirect="))]
    want = {"Microsoft 365": "include:spf.protection.outlook.com", "Google Workspace": "include:_spf.google.com"}.get(mx_provider)
    if want and want not in [k.lower() for k in keep]:
        keep.insert(0, want)
    ending = "-all" if current.split() and current.split()[-1].lower() == "-all" else "~all"  # never weaken an existing -all
    return "v=spf1 " + " ".join(keep + [ending]) if keep else "v=spf1 " + (want + " " if want else "") + ending


# --------------------------------------------------------------------------------------------- DMARC
def check_dmarc(resolve: Resolver, domain: str, rep: Report) -> dict:
    recs = [t for t in resolve(f"_dmarc.{domain}", "TXT") if t.lower().startswith("v=dmarc1")]
    rep.records["dmarc"] = recs
    rua = f"mailto:dmarc-reports@{domain}"
    stage = {"monitor": f"v=DMARC1; p=none; rua={rua}; fo=1", "quarantine": f"v=DMARC1; p=quarantine; pct=100; rua={rua}; fo=1",
             "reject": f"v=DMARC1; p=reject; rua={rua}; fo=1"}
    rep.recommended["dmarc_rollout"] = [
        {"when": "now", "record": stage["monitor"], "why": "collect reports and find every service that sends as you"},
        {"when": "after 2-4 weeks of clean reports", "record": stage["quarantine"], "why": "spoofed mail goes to junk"},
        {"when": "after another 2-4 weeks", "record": stage["reject"], "why": "spoofed mail is refused - full protection"}]
    if not recs:
        rep.add("critical", "DMARC", "No DMARC record - nothing tells receivers to reject fake emails from this domain, and Google/Yahoo/Microsoft "
                "now expect one from bulk senders.", f"Add TXT at _dmarc.{domain}: {stage['monitor']}", 35)
        return {}
    if len(recs) > 1:
        rep.add("critical", "DMARC", "More than one DMARC record - receivers ignore DMARC entirely.", "Keep exactly one _dmarc TXT record.", 30)
    t = tags(recs[0])
    p = t.get("p", "").lower()
    if p not in ("none", "quarantine", "reject"):
        rep.add("critical", "DMARC", f"DMARC record is invalid (p={p or 'missing'}).", f"Replace with: {stage['monitor']}", 30)
        return t
    if p == "none":
        rep.add("warn", "DMARC", "DMARC is monitor-only (p=none): fake emails still get delivered.",
                f"When reports look clean, move to: {stage['quarantine']}", 15)
    elif p == "quarantine":
        rep.add("ok", "DMARC", "DMARC quarantines spoofed mail." + ("" if t.get("pct", "100") == "100" else f" (only {t['pct']}% - raise pct to 100)"))
        rep.add("info", "DMARC", "Next step: p=reject for full protection.", stage["reject"], 3)
    else:
        rep.add("ok", "DMARC", "DMARC is at p=reject - spoofed mail is refused.")
    if t.get("pct", "100") != "100" and p != "none":
        rep.add("warn", "DMARC", f"pct={t['pct']} - the policy only applies to {t['pct']}% of failing mail.", "Set pct=100 (or remove pct).", 5)
    if "rua" not in t:
        rep.add("warn", "DMARC", "No rua= reporting address - you're blind to who is sending as you.", f"Add rua={rua} (or a DMARC reporting service).", 5)
    if t.get("sp", "").lower() == "none" and p != "none":
        rep.add("warn", "DMARC", "sp=none leaves subdomains unprotected - attackers spoof billing." + domain + " instead.", "Remove sp= or set it to match p.", 5)
    return t


# ---------------------------------------------------------------------------------------------- DKIM
def dkim_key_bits(p: str) -> int | None:
    try:
        n = len(base64.b64decode(p + "=" * (-len(p) % 4)))
    except ValueError:
        return None
    return 1024 if n < 200 else 2048 if n < 400 else 4096  # DER SubjectPublicKeyInfo sizes: ~162 / ~294 / ~550 bytes


def check_dkim(resolve: Resolver, domain: str, rep: Report, mx_provider: str, selectors: list[str] | None = None) -> None:
    found = {}
    for sel in selectors or DKIM_SELECTORS:
        for rec in resolve(f"{sel}._domainkey.{domain}", "TXT"):
            if "p=" in rec.lower() or rec.lower().startswith("v=dkim1"):
                found[sel] = rec
    rep.records["dkim"] = {s: r[:80] + ("…" if len(r) > 80 else "") for s, r in found.items()}
    if not found:
        if mx_provider == "Microsoft 365":
            fix = ("Turn on DKIM in Microsoft Defender: Email & collaboration → Policies → Email authentication settings → DKIM → select the domain → "
                   "Enable. It shows two CNAMEs (selector1._domainkey and selector2._domainkey) to add at your DNS host first - copy them from there.")
        elif mx_provider == "Google Workspace":
            fix = "Admin console → Apps → Google Workspace → Gmail → Authenticate email → Generate new record (2048-bit), add the TXT at google._domainkey, then Start authentication."
        else:
            fix = "Enable DKIM signing in your mail provider and publish the TXT/CNAME it gives you."
        rep.add("critical", "DKIM", f"No DKIM key found on common selectors ({', '.join((selectors or DKIM_SELECTORS)[:6])}…) - mail isn't signed, "
                "so DMARC can only pass on SPF, which breaks on forwarding.", fix, 25)
        return
    for sel, rec in found.items():
        p = tags(rec).get("p", "")
        if not p:
            rep.add("warn", "DKIM", f"Selector {sel} has an empty key (revoked).", "Fine if retired on purpose; otherwise re-enable signing.", 2)
            continue
        bits = dkim_key_bits(p)
        if bits == 1024:
            rep.add("warn", "DKIM", f"Selector {sel} uses a 1024-bit key - still accepted, but 2048-bit is recommended.", "Rotate to a 2048-bit key in your mail provider.", 3)
    if mx_provider == "Microsoft 365" and not {"selector1", "selector2"} & set(found):
        rep.add("warn", "DKIM", "Mail is in Microsoft 365 but its DKIM selectors aren't published - M365 is probably signing as onmicrosoft.com.",
                "Enable DKIM for the custom domain in Defender (see above).", 8)
    if not any(f.area == "DKIM" and f.level in ("critical", "warn") for f in rep.findings):
        rep.add("ok", "DKIM", f"DKIM keys published on: {', '.join(found)}")


# ------------------------------------------------------------------------------------- MX & transport
def mx_provider(mx: list[str]) -> str:
    hosts = " ".join(mx).lower()
    if "mail.protection.outlook.com" in hosts:
        return "Microsoft 365"
    if "google.com" in hosts or "googlemail.com" in hosts:
        return "Google Workspace"
    for key, name in (("mimecast", "Mimecast"), ("pphosted", "Proofpoint"), ("messagelabs", "Broadcom Email Security"),
                      ("zoho", "Zoho"), ("ionos", "IONOS"), ("secureserver", "GoDaddy"), ("fasthosts", "Fasthosts")):
        if key in hosts:
            return name
    return "other" if mx else "none"


def check_transport(resolve: Resolver, domain: str, rep: Report) -> None:
    sts = [t for t in resolve(f"_mta-sts.{domain}", "TXT") if t.lower().startswith("v=stsv1")]
    rpt = [t for t in resolve(f"_smtp._tls.{domain}", "TXT") if t.lower().startswith("v=tlsrptv1")]
    rep.records["mta_sts"], rep.records["tls_rpt"] = sts, rpt
    if not sts:
        rep.add("info", "MTA-STS", "No MTA-STS - mail to this domain can be downgraded to unencrypted by an attacker on the path.",
                f"Optional hardening: publish _mta-sts.{domain} TXT 'v=STSv1; id=20260101' and https://mta-sts.{domain}/.well-known/mta-sts.txt "
                "(start with mode: testing).", 5)
    if not rpt:
        rep.add("info", "TLS-RPT", "No TLS-RPT - you won't hear about TLS delivery failures.", f"Add TXT at _smtp._tls.{domain}: v=TLSRPTv1; rua=mailto:tls-reports@{domain}", 2)


def check_domain(domain: str, resolve: Resolver | None = None, selectors: list[str] | None = None) -> Report:
    domain = domain.strip().lower().rstrip(".")
    domain = re.sub(r"^(https?://)?(www\.)?", "", domain).split("/")[0]
    if not re.fullmatch(r"(?=.{4,253}$)([a-z0-9-]{1,63}\.)+[a-z]{2,63}", domain):
        raise ToolError(f"{domain!r} doesn't look like a domain")
    resolve = resolve or doh_resolver()
    rep = Report(domain)
    mx = sorted(resolve(domain, "MX"), key=lambda r: int(r.split()[0]) if r.split()[0].isdigit() else 99)
    rep.records["mx"] = mx
    rep.provider = mx_provider(mx)
    null_mx = mx == ["0 ."]
    if not mx:
        rep.add("warn", "MX", "No MX records - this domain can't receive email.",
                "If it never receives mail, publish a null MX (0 .) and 'v=spf1 -all' so it can't be spoofed either.", 5)
    elif null_mx:
        rep.add("ok", "MX", "Null MX - the domain explicitly doesn't receive mail.")
    else:
        rep.add("ok", "MX", f"Mail is handled by {rep.provider} ({mx[0].split()[-1].rstrip('.')})")
    check_spf(resolve, domain, rep, rep.provider)
    check_dmarc(resolve, domain, rep)
    if not null_mx:
        check_dkim(resolve, domain, rep, rep.provider, selectors)
        check_transport(resolve, domain, rep)
    order = {"critical": 0, "warn": 1, "info": 2, "ok": 3}
    rep.findings.sort(key=lambda f: order[f.level])
    return rep


def grade(score: int) -> str:
    return "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"


def render(rep: Report) -> str:
    icon = {"critical": "🔴", "warn": "🟡", "info": "🔵", "ok": "✅"}
    lines = [f"# Email security: {rep.domain} - {rep.score}/100 (grade {grade(rep.score)})", f"Mail provider: {rep.provider}", ""]
    for f in rep.findings:
        lines.append(f"{icon[f.level]} **{f.area}** - {f.message}")
        if f.fix:
            lines.append(f"   ↳ Fix: {f.fix}")
    if rep.recommended.get("spf"):
        lines += ["", "## Recommended SPF", f"TXT @  {rep.recommended['spf']}"]
    if rep.recommended.get("dmarc_rollout"):
        lines += ["", "## DMARC rollout"] + [f"{i + 1}. {s['when']}: TXT _dmarc  {s['record']}  ({s['why']})" for i, s in enumerate(rep.recommended["dmarc_rollout"])]
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------------- MCP
srv = Server("email-dns-doctor", "0.1.0", instructions="DNS checks are live lookups. Quote the exact records to add; never invent a DKIM CNAME target - say where to copy it from.")


@srv.tool("check_domain", "Full email-security check of a domain: score, findings in priority order, exact fixes, recommended SPF and a staged DMARC rollout.",
          {"domain": {"type": "string"}, "dkim_selectors": {"type": "array", "items": {"type": "string"}, "description": "extra selectors to try"}}, ["domain"])
def t_check_domain(domain: str, dkim_selectors: list | None = None):
    sel = (DKIM_SELECTORS + [s for s in dkim_selectors or [] if s not in DKIM_SELECTORS]) if dkim_selectors else None
    rep = check_domain(domain, selectors=sel)
    return {"report": render(rep), "data": asdict(rep)}


@srv.tool("compare_domains", "Check several client domains and return a league table (worst first) - for portfolio reviews.",
          {"domains": {"type": "array", "items": {"type": "string"}, "maxItems": 40}}, ["domains"])
def t_compare(domains: list):
    rows = []
    for d in domains:
        try:
            r = check_domain(d)
            rows.append({"domain": r.domain, "score": r.score, "grade": grade(r.score), "provider": r.provider,
                         "critical": [f"{f.area}: {f.message}" for f in r.findings if f.level == "critical"]})
        except ToolError as e:
            rows.append({"domain": d, "error": str(e)})
    return sorted(rows, key=lambda r: r.get("score", -1))


@srv.tool("explain_record", "Explain a pasted SPF or DMARC record (no DNS lookup): what each part means and what's risky.",
          {"record": {"type": "string"}}, ["record"])
def t_explain(record: str):
    r = record.strip().strip('"')
    if r.lower().startswith("v=spf1"):
        terms = r.split()[1:]
        meaning = {"+": "pass", "-": "fail (reject)", "~": "softfail (junk)", "?": "neutral"}
        out = []
        for t in terms:
            q = t[0] if t[0] in "+-~?" else "+"
            body = t.lstrip("+-~?")
            if body.lower() == "all":
                out.append(f"{t}: everything else → {meaning[q]}" + ("  ⚠ authorises the whole internet!" if q == "+" else ""))
            elif body.lower().startswith("include:"):
                tgt = body.split(":", 1)[1]
                out.append(f"{t}: also allow servers listed by {tgt}" + (f" ({PROVIDERS[tgt]})" if tgt in PROVIDERS else "") + " - costs 1 DNS lookup + its own")
            elif body.lower().startswith(("ip4:", "ip6:")):
                out.append(f"{t}: allow this IP/range (no DNS lookup)")
            else:
                out.append(f"{t}: {body.split(':')[0]} mechanism (1 DNS lookup)")
        return {"type": "SPF", "terms": out}
    if r.lower().startswith("v=dmarc1"):
        names = {"p": "policy for the domain", "sp": "policy for subdomains", "pct": "% of failing mail the policy applies to",
                 "rua": "where aggregate reports go", "ruf": "where failure reports go", "adkim": "DKIM alignment (r=relaxed, s=strict)",
                 "aspf": "SPF alignment (r=relaxed, s=strict)", "fo": "when to send failure reports"}
        return {"type": "DMARC", "tags": {k: f"{v}  - {names.get(k, 'tag')}" for k, v in tags(r).items()}}
    raise ToolError("paste a record starting v=spf1 or v=DMARC1")


def main(argv: list[str]) -> int:
    if "--mcp" in argv:
        srv.run()
        return 0
    doms = [a for a in argv if not a.startswith("-")]
    if not doms:
        print(__doc__)
        return 2
    worst = 100
    for d in doms:
        rep = check_domain(d)
        worst = min(worst, rep.score)
        print(json.dumps(asdict(rep), indent=1) if "--json" in argv else render(rep) + "\n")
    return 0 if worst >= 60 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

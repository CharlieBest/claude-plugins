import base64
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

import pytest

from conftest import ROOT, call

SERVERS = [("halopsa", "halo.py"), ("m365-admin", "m365.py"), ("email-dns-doctor", "dnsdoctor.py"), ("fortigate-fleet", "fleet.py"), ("ninjaone", "ninja.py")]


# ------------------------------------------------------------------------------------------------ repo
def test_shared_lib_copies_in_sync():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/sync_lib.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_every_plugin_is_in_the_marketplace():
    listed = {p["name"] for p in json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"]}
    on_disk = {p.parent.parent.name for p in ROOT.glob("plugins/*/.claude-plugin/plugin.json")}
    assert listed == on_disk


@pytest.mark.parametrize("plugin,script", SERVERS)
def test_servers_speak_mcp_over_stdio(plugin, script):
    args = [sys.executable, str(ROOT / "plugins" / plugin / "server" / script)] + (["--mcp"] if plugin == "email-dns-doctor" else [])
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "nope"}]
    p = subprocess.run(args, input="\n".join(json.dumps(m) for m in msgs) + "\nnot json\n", capture_output=True, text=True, timeout=20,
                       env={"PATH": "/usr/bin:/bin", "FLEET_EXAMPLE_DIR": str(ROOT / "plugins/fortigate-fleet/examples")})
    out = [json.loads(line) for line in p.stdout.splitlines()]
    assert out[0]["result"]["protocolVersion"] == "2025-06-18"
    tools = out[1]["result"]["tools"]
    assert tools and all(t["inputSchema"]["type"] == "object" and "readOnlyHint" in t["annotations"] for t in tools)
    assert out[2]["error"]["code"] == -32601 and out[3]["error"]["code"] == -32700


def test_plugin_tool_names_in_commands_exist():
    """allowed-tools in commands must reference tools the server really registers (catches typos)."""
    for plugin, script in SERVERS:
        pj = json.loads((ROOT / "plugins" / plugin / ".claude-plugin/plugin.json").read_text())
        server_key = next(iter(pj["mcpServers"]))
        src = (ROOT / "plugins" / plugin / "server" / script).read_text()
        for cmd in (ROOT / "plugins" / plugin).glob("commands/*.md"):
            for name in __import__("re").findall(rf"mcp__plugin_{plugin}_{server_key}__(\w+)", cmd.read_text()):
                assert f'"{name}"' in src, f"{cmd.name} references unknown tool {name}"


# ----------------------------------------------------------------------------------------------- Halo
def iso(hours_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def halo_api(fake):
    fake.route("POST", "/auth/token", {"access_token": "tok-123456", "expires_in": 3600})
    tickets = [
        {"id": 1, "summary": "Printer jam", "client_name": "Tattu", "status_id": 1, "priority_id": 4, "agent_id": 5, "agent_name": "Sam", "dateoccurred": iso(2)},
        {"id": 2, "summary": "EPOS tills down in main bar", "client_name": "Hickory's", "status_id": 1, "priority_id": 1, "dateoccurred": iso(0.5),
         "details": "<p>All tills offline</p>"},
        {"id": 3, "summary": "New starter", "client_name": "Tattu", "status_id": 2, "priority_id": 3, "agent_id": 5, "dateoccurred": iso(70)},
    ]
    fake.route("GET", "/api/Tickets", lambda q, b: (200, {"record_count": 3, "tickets": tickets if q.get("open_only") != "false"
                                                          else [{**tickets[1], "id": 900, "dateclosed": iso(500)}]}))
    fake.route("GET", "/api/Tickets/2", {**tickets[1], "details": "<p>All tills <b>offline</b></p><script>x</script>"})
    fake.route("GET", "/api/Status", [{"id": 1, "name": "New"}, {"id": 2, "name": "In Progress"}])
    fake.route("GET", "/api/Actions", {"actions": [{"who": "Sam", "outcome": "Resolved", "note": "Rebooted the EPOS switch - PoE budget exceeded", "timetaken": 0.5}]})
    fake.route("GET", "/api/Client", {"clients": [{"id": 7, "name": "Tattu"}, {"id": 8, "name": "Tattu Dubai"}]})
    fake.route("POST", "/api/Actions", [{"id": 55}])
    return fake


def test_halo_triage_puts_the_outage_first(load, halo_api):
    halo = load("halopsa", "halo", HALO_URL=halo_api.url, HALO_CLIENT_ID="id", HALO_CLIENT_SECRET="sekrit-value", HALO_ALLOW_WRITES="false")
    err, q = call(halo, "triage_queue")
    assert not err and q[0]["id"] == 2 and "outage/payment words" in q[0]["why"] and "unassigned" in q[0]["why"]
    assert q[0]["status"] == "New"
    _, t = call(halo, "get_ticket", id=2)
    assert t["details"] == "All tills offline" and t["actions"][0]["minutes"] == 30
    _, sim = call(halo, "find_similar", id=2)
    assert sim[0]["id"] == 900 and "PoE" in sim[0]["resolution"]
    err, msg = call(halo, "client_summary", client="Tatt")
    assert err and "several clients match" in msg
    assert "add_private_note" not in halo.srv.tools  # read-only by default
    token_req = next(c for c in halo_api.calls if c[1] == "/auth/token")
    assert token_req[3]["grant_type"] == ["client_credentials"]
    assert all(c[4].get("Authorization") == "Bearer tok-123456" for c in halo_api.calls if c[1].startswith("/api/"))


def test_halo_writes_are_private_only(load, halo_api):
    halo = load("halopsa", "halo", HALO_URL=halo_api.url, HALO_CLIENT_ID="id", HALO_CLIENT_SECRET="s3cret!", HALO_ALLOW_WRITES="true")
    err, out = call(halo, "log_time", id=2, minutes=15, note="Checked switch")
    assert not err and "15 min" in out
    body = next(c[3] for c in halo_api.calls if c[0] == "POST" and c[1] == "/api/Actions")
    assert body == [{"ticket_id": 2, "outcome": "Private Note", "note": "Checked switch", "hiddenfromuser": True, "timetaken": 0.25}]
    assert call(halo, "log_time", id=2, minutes=0, note="x")[0]
    assert not any("email" in n.lower() for n in halo.srv.tools)


def test_secrets_never_leak_into_errors(load, fake):
    fake.route("POST", "/auth/token", lambda q, b: (401, {"error": f"bad secret {b['client_secret'][0]}"}))
    halo = load("halopsa", "halo", HALO_URL=fake.url, HALO_CLIENT_ID="id", HALO_CLIENT_SECRET="very-secret-123", HALO_ALLOW_WRITES="")
    err, msg = call(halo, "search_tickets", query="x")
    assert err and "very-secret-123" not in msg and "[secret]" in msg


# ---------------------------------------------------------------------------------------------- M365
@pytest.fixture
def graph(fake):
    fake.route("POST", "/tid-tattu/oauth2/v2.0/token", {"access_token": "graph-token", "expires_in": 3600})
    users = [
        {"id": "u1", "displayName": "Charlie", "userPrincipalName": "charlie@tattu.co.uk", "accountEnabled": True, "assignedLicenses": [{"skuId": "bp"}],
         "signInActivity": {"lastSignInDateTime": iso(1)}},
        {"id": "u2", "displayName": "Sam Bar", "userPrincipalName": "sam@tattu.co.uk", "accountEnabled": True, "assignedLicenses": [{"skuId": "bp"}],
         "signInActivity": {"lastSignInDateTime": iso(24 * 200)}},
        {"id": "u3", "displayName": "Old Leaver", "userPrincipalName": "old@tattu.co.uk", "accountEnabled": False, "assignedLicenses": [{"skuId": "bp"}]},
    ]
    fake.route("GET", "/v1.0/users", lambda q, b: (200, {"value": users[:2], "@odata.nextLink": fake.url + "/v1.0/users-page2"}))
    fake.route("GET", "/v1.0/users-page2", {"value": users[2:]})
    fake.route("GET", "/v1.0/users/sam@tattu.co.uk", users[1])
    fake.route("GET", "/v1.0/domains", {"value": [{"id": "tattu.co.uk", "isVerified": True}, {"id": "tattu.onmicrosoft.com", "isVerified": True}]})
    fake.route("GET", "/v1.0/users/u1/mailFolders/inbox/messageRules", {"value": []})
    fake.route("GET", "/v1.0/users/u2/mailFolders/inbox/messageRules", {"value": [
        {"displayName": ".", "isEnabled": True, "actions": {"forwardTo": [{"emailAddress": {"address": "attacker@evil.example"}}]}},
        {"displayName": "Tidy", "isEnabled": True, "conditions": {"subjectContains": ["invoice"]}, "actions": {"moveToFolder": "RSS", "markAsRead": True}},
        {"displayName": "Boss", "isEnabled": True, "actions": {"forwardTo": [{"emailAddress": {"address": "gm@tattu.co.uk"}}]}}]})
    fake.route("GET", "/v1.0/reports/authenticationMethods/userRegistrationDetails", {"value": [
        {"userPrincipalName": "charlie@tattu.co.uk", "isAdmin": True, "isMfaRegistered": False, "methodsRegistered": []},
        {"userPrincipalName": "sam@tattu.co.uk", "isAdmin": False, "isMfaRegistered": True, "methodsRegistered": ["mobilePhone"]}]})
    fake.route("GET", "/v1.0/directoryRoles", {"value": [{"displayName": "Global Administrator", "members": [{"userPrincipalName": "charlie@tattu.co.uk"}]}]})
    fake.route("GET", "/v1.0/subscribedSkus", {"value": [{"skuId": "bp", "skuPartNumber": "SPB", "prepaidUnits": {"enabled": 5}, "consumedUnits": 3}]})
    fake.route("GET", "/v1.0/policies/identitySecurityDefaultsEnforcementPolicy", {"isEnabled": False})
    fake.route("GET", "/v1.0/identity/conditionalAccess/policies", {"value": []})
    fake.route("GET", "/v1.0/identityProtection/riskyUsers", {"error": "needs P2"}, status=403)
    for m, p in (("PATCH", "/v1.0/users/u2"), ("POST", "/v1.0/users/u2/revokeSignInSessions"), ("POST", "/v1.0/users/u2/assignLicense")):
        fake.route(m, p, None, status=204)
    return fake


def m365(load, graph, writes="false"):
    return load("m365-admin", "m365", M365_GRAPH_URL=graph.url + "/v1.0", M365_LOGIN_URL=graph.url, M365_CLIENT_ID="app",
                M365_CLIENT_SECRET="graph-secret", M365_TENANTS="tattu=tid-tattu", M365_ALLOW_WRITES=writes)


def test_m365_forwarding_audit_finds_bec_rules(load, graph):
    mod = m365(load, graph)
    _, r = call(mod, "forwarding_audit")
    why = [w for f in r["suspicious_rules"] for w in f["why"]]
    assert any("attacker@evil.example" in w for w in why) and any("invoice" in w for w in why) and any("'.'" in w for w in why)
    assert not any("gm@tattu.co.uk" in w for w in why)  # internal forward is fine
    assert r["mailboxes_checked"] == 2  # disabled leaver skipped; paging followed


def test_m365_health_check_scores_and_degrades(load, graph):
    mod = m365(load, graph)
    err, h = call(mod, "health_check")
    assert not err, h
    assert h["score"] < 40
    assert any("MFA for everyone" in f for f in h["top_fixes"]) and any("charlie@tattu.co.uk" in f for f in h["top_fixes"])
    assert any("licences are assigned to disabled accounts" in f for f in h["top_fixes"])
    assert any("P2" in n or "403" in n for n in h["baseline"]["notes"])  # optional report degrades, doesn't fail
    assert h["mfa"]["sms_or_voice_only"] == ["sam@tattu.co.uk"]
    _, st = call(mod, "stale_accounts", days=90)
    assert [s["upn"] for s in st["stale"]] == ["sam@tattu.co.uk"]
    assert call(mod, "mfa_report", tenant="nope")[0]


def test_m365_offboard_needs_exact_upn(load, graph):
    mod = m365(load, graph, writes="true")
    err, msg = call(mod, "offboard_user", tenant="tattu", user="sam@tattu.co.uk", confirm_upn="sam@tattu.com")
    assert err and "nothing changed" in msg
    assert not any(c[0] in ("PATCH", "POST") and "/users/u2" in c[1] for c in graph.calls)
    err, r = call(mod, "offboard_user", tenant="tattu", user="sam@tattu.co.uk", confirm_upn="SAM@tattu.co.uk")
    assert not err and r["done"][:2] == ["sign-in blocked", "all sessions revoked"] and "licences removed" in r["done"]
    patch = next(c for c in graph.calls if c[0] == "PATCH")
    assert patch[3] == {"accountEnabled": False}
    assert "offboard_user" not in m365(load, graph).srv.tools


# ---------------------------------------------------------------------------------------------- Ninja
def test_ninja_on_fire_and_patches(load, fake):
    now = time.time()
    fake.route("POST", "/ws/oauth/token", {"access_token": "n-token", "expires_in": 3600})
    fake.route("GET", "/v2/organizations", [{"id": 1, "name": "Tattu"}, {"id": 2, "name": "Hickory's"}])
    devs = [{"id": 10, "organizationId": 1, "systemName": "TATTU-SRV-01", "nodeClass": "WINDOWS_SERVER", "offline": True, "lastContact": now - 3600},
            {"id": 11, "organizationId": 2, "systemName": "HICK-TILL-PC", "nodeClass": "WINDOWS_WORKSTATION", "offline": False, "lastContact": now}]
    fake.route("GET", "/v2/devices-detailed", devs)
    fake.route("GET", "/v2/alerts", [{"deviceId": 11, "severity": "MINOR", "message": "CPU high"}])
    fake.route("GET", "/v2/queries/os-patch-installs", {"results": [{"deviceId": 11, "name": "KB5050001"}]})
    fake.route("GET", "/v2/queries/volumes", {"results": [{"deviceId": 10, "name": "C:", "capacity": 100e9, "freeSpace": 3e9}]})
    fake.route("GET", "/v2/queries/antivirus-threats", {"results": []})
    fake.route("GET", "/v2/queries/os-patches", {"results": [{"deviceId": 11, "name": "KB1", "severity": "CRITICAL"}]})
    mod = load("ninjaone", "ninja", NINJA_BASE_URL=fake.url, NINJA_CLIENT_ID="c", NINJA_CLIENT_SECRET="s")
    _, r = call(mod, "on_fire")
    assert r["issues"][0]["issue"].startswith("SERVER OFFLINE") and r["issues"][0]["client"] == "Tattu"
    assert any("low disk on C:" in i["issue"] for i in r["issues"])
    assert r["clients_by_pain"][0][0] == "Tattu"
    _, p = call(mod, "patch_compliance")
    assert {x["org"]: x["compliance_pct"] for x in p} == {"Hickory's": 0.0, "Tattu": 100.0}
    tok = next(c for c in fake.calls if c[1] == "/ws/oauth/token")
    assert tok[3]["scope"] == ["monitoring"]  # read-only scope


# ------------------------------------------------------------------------------------------------ DNS
def fake_dns(records: dict):
    return lambda name, rtype: records.get((name, rtype), [])


def dk(nbytes: int) -> str:
    return "v=DKIM1; k=rsa; p=" + base64.b64encode(b"x" * nbytes).decode()


@pytest.fixture
def dns(load):
    return load("email-dns-doctor", "dnsdoctor")


def test_dns_good_m365_domain(dns):
    r = dns.check_domain("Good.co.uk", fake_dns({
        ("good.co.uk", "MX"): ["0 good-co-uk.mail.protection.outlook.com."],
        ("good.co.uk", "TXT"): ["v=spf1 include:spf.protection.outlook.com -all", "MS=ms123"],
        ("spf.protection.outlook.com", "TXT"): ["v=spf1 ip4:40.92.0.0/15 -all"],
        ("_dmarc.good.co.uk", "TXT"): ["v=DMARC1; p=reject; rua=mailto:d@good.co.uk"],
        ("selector1._domainkey.good.co.uk", "TXT"): [dk(294)],
        ("_mta-sts.good.co.uk", "TXT"): ["v=STSv1; id=1"], ("_smtp._tls.good.co.uk", "TXT"): ["v=TLSRPTv1; rua=mailto:t@good.co.uk"]}))
    assert r.score == 100 and r.provider == "Microsoft 365"
    assert r.recommended["spf"] == "v=spf1 include:spf.protection.outlook.com -all"  # never weakens -all
    assert not [f for f in r.findings if f.level in ("critical", "warn")]


def test_dns_catches_the_classic_mistakes(dns):
    recs = {("bad.com", "MX"): ["10 bad-com.mail.protection.outlook.com."],
            ("bad.com", "TXT"): ["v=spf1 include:a.example include:b.example +all", "v=spf1 ip4:1.2.3.4 ~all"],
            ("_dmarc.bad.com", "TXT"): ["v=DMARC1; p=quarantine; pct=50; sp=none"],
            ("selector1._domainkey.bad.com", "TXT"): [dk(162)]}
    for i in range(12):  # nested includes blowing the 10-lookup limit
        recs[("a.example" if i == 0 else f"n{i}.example", "TXT")] = [f"v=spf1 include:n{i + 1}.example"]
    recs[("n12.example", "TXT")] = ["v=spf1 ip4:5.6.7.8"]
    r = dns.check_domain("bad.com", fake_dns(recs))
    msgs = " | ".join(f.message for f in r.findings)
    for expect in ["2 SPF records", "DNS lookups - the limit is 10", "+all", "doesn't include it", "pct=50", "sp=none", "1024-bit", "no rua"]:
        assert expect.lower() in msgs.lower(), expect
    assert r.score < 20 and r.findings[0].level == "critical"


def test_dns_missing_everything_gives_staged_fixes(dns):
    r = dns.check_domain("https://www.nothing.co.uk/contact", fake_dns({("nothing.co.uk", "MX"): ["1 smtp.google.com."]}))
    assert r.domain == "nothing.co.uk" and r.provider == "Google Workspace"
    assert any("No SPF" in f.message for f in r.findings) and "include:_spf.google.com" in r.recommended["spf"]
    assert [s["record"].split(";")[1].strip() for s in r.recommended["dmarc_rollout"]] == ["p=none", "p=quarantine", "p=reject"]
    assert any("Gmail → Authenticate email" in f.fix for f in r.findings if f.area == "DKIM")
    with pytest.raises(dns.ToolError):
        dns.check_domain("not a domain", fake_dns({}))


def test_dns_null_mx_and_explain(dns):
    r = dns.check_domain("parked.uk", fake_dns({("parked.uk", "MX"): ["0 ."], ("parked.uk", "TXT"): ["v=spf1 -all"],
                                                ("_dmarc.parked.uk", "TXT"): ["v=DMARC1; p=reject; rua=mailto:x@y.uk"]}))
    assert r.score == 100 and "dkim" not in r.records
    _, e = call(dns, "explain_record", record="v=spf1 include:_spf.google.com +all")
    assert "Google Workspace" in e["terms"][0] and "whole internet" in e["terms"][1]


# ---------------------------------------------------------------------------------------------- Fleet
@pytest.fixture
def fleet(load, tmp_path):
    ex = tmp_path / "ex"
    shutil.copytree(ROOT / "plugins/fortigate-fleet/examples", ex)
    return load("fortigate-fleet", "fleet", FLEET_FILE=str(ex / "fleet.json")), ex


def test_fleet_firmware_audit_drift(fleet):
    mod, _ = fleet
    _, fw = call(mod, "firmware_report")
    assert [d["level"] for d in fw["devices"]] == ["critical", "warn", "ok"] and fw["devices"][0]["name"] == "hickorys-chester-fw01"
    _, au = call(mod, "fleet_audit")
    worst = au[0]
    assert worst["name"] == "hickorys-chester-fw01" and worst["critical"] == 2
    checks = {f["check"] for f in worst["findings"]}
    assert {"wan-admin", "wan-any", "any-any", "logging", "crypto", "admin-trusthost"} <= checks
    dxb = next(d for d in au if d["name"] == "tattu-dxb-fw01")
    assert any(f["check"] == "ssl-vpn" for f in dxb["findings"])
    mcr = next(d for d in au if d["name"] == "tattu-mcr-fw01")
    assert mcr["critical"] == 0 and not any(f["check"] == "wan-admin" for f in mcr["findings"])
    _, dr = call(mod, "drift_report", devices="Hickory's")
    issues = {(x["path"], x.get("key")) for x in dr[0]["drift"]}
    assert ("system interface edit wan", "allowaccess") in issues and ("system global", "timezone") in issues and ("system ntp", None) in issues


def test_fleet_audit_tracking_and_live_needs_token(fleet):
    mod, ex = fleet
    _, due = call(mod, "due_audits", days=90)
    assert {d["name"] for d in due} == {"hickorys-chester-fw01", "tattu-dxb-fw01"}
    call(mod, "record_audit", device="tattu-dxb-fw01", notes="Q4")
    assert json.loads((ex / "audits.json").read_text())["tattu-dxb-fw01"]["notes"] == "Q4"
    err, msg = call(mod, "live_status", device="tattu-mcr-fw01")
    assert err and "token_env" in msg


def test_fortios_parser_nested(load):
    load("fortigate-fleet", "fleet", FLEET_FILE="/nonexistent")
    from fortios_config import parse
    c = parse('#config-version=FGT60F-7.4.8-FW-build2795-1:opmode=0\nconfig system interface\n edit "port1"\n  set allowaccess ping https\n'
              '  config ipv6\n   set ip6-mode static\n  end\n next\nend\nconfig firewall policy\n edit 3\n  set name "has \\"quotes\\""\n'
              '  set srcaddr "a b" "c"\n  unset comments\n next\nend\n')
    assert (c.model, c.version) == ("FGT60F", "7.4.8")
    p1 = c.root.get("system interface").edits["port1"]
    assert p1.sets["allowaccess"] == ["ping", "https"] and p1.configs["ipv6"].val("ip6-mode") == "static"
    assert c.root.get("firewall policy").edits["3"].sets["srcaddr"] == ["a b", "c"]

#!/usr/bin/env python3
"""UserPromptSubmit hook: stop secrets (always) and personal data (configurable) reaching the model.

Mode (plugin option pii_mode): warn (default) | block | off. Secrets are always blocked.
If pii_shield_url is set, personal data detection uses a running pii-shield (POST /v1/redact) instead of
the built-in patterns, falling back to them if it's unreachable.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patterns import find_pii, find_secrets  # noqa: E402


def pii_via_shield(url: str, text: str) -> list[str] | None:
    try:
        req = urllib.request.Request(url.rstrip("/") + "/v1/redact", data=json.dumps({"text": text}).encode(),
                                     headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as r:
            body = json.load(r)
        return [f"{k.lower().replace('_', ' ')} ×{n}" for k, n in (body.get("redactions") or {}).items() if k != "SECRET"]
    except Exception:  # noqa: BLE001 - fall back to local patterns
        return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0  # never break the user's session on bad input
    prompt = event.get("prompt", "") or ""
    mode = os.environ.get("CLAUDE_PLUGIN_OPTION_PII_MODE", "warn").lower()
    allow = {a.strip() for a in os.environ.get("CLAUDE_PLUGIN_OPTION_PII_ALLOW", "").split(",") if a.strip()}

    secrets = find_secrets(prompt)
    if secrets:
        kinds = sorted({h.kind for h in secrets})
        print(json.dumps({
            "decision": "block",
            "reason": f"ai-safety-gate blocked this prompt: it contains {', '.join(kinds)} ({', '.join(h.masked() for h in secrets[:3])}). "
                      "Remove the secret (use an environment variable or secret manager reference) and send it again. "
                      "If it was a real credential, rotate it.",
        }))
        return 0

    if mode == "off":
        return 0
    url = os.environ.get("CLAUDE_PLUGIN_OPTION_PII_SHIELD_URL", "").strip()
    found = pii_via_shield(url, prompt) if url else None
    if found is None:
        hits = find_pii(prompt, allow)
        found = sorted({h.kind for h in hits})
    if not found:
        return 0

    if mode == "block":
        print(json.dumps({"decision": "block", "reason": f"ai-safety-gate: this prompt contains personal data ({', '.join(found)}). "
                                                         "Remove or anonymise it, or set pii_mode to 'warn' to allow it with a warning."}))
        return 0
    print(json.dumps({
        "systemMessage": f"⚠ ai-safety-gate: this prompt contains personal data ({', '.join(found)}). It was sent; consider anonymising next time.",
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": "The user's message contains personal data. Do not repeat it unnecessarily, do not write it to new files, "
                                 "logs or commits, and prefer placeholders in any code or examples you produce.",
        },
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())

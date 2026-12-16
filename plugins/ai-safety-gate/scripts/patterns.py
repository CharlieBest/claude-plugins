"""Shared secret and PII detectors for ai-safety-gate hooks. Standard library only."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

SECRET_PATTERNS = [
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY(?: BLOCK)?-----")),
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("OpenAI API key", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_\-]{20,}")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Stripe secret key", re.compile(r"\b(?:sk|rk)_live_[0-9A-Za-z]{20,}\b")),
    ("Azure storage key", re.compile(r"AccountKey=[A-Za-z0-9+/=]{60,}")),
    ("password in URL", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s:/@]+:[^\s@/]{3,}@[^\s/]+", re.I)),
]
ASSIGNMENT = re.compile(r"(?i)\b(api[_-]?key|secret|passw(?:or)?d|token|client[_-]?secret|access[_-]?key)\b\s*[:=]\s*['\"]?([^\s'\"]{12,})")
PLACEHOLDER = re.compile(r"(?i)^(x+|\*+|<.*>|\$\{.*\}|\{\{.*\}\}|your[_-].*|changeme|example.*|dummy.*|test.*|placeholder.*|redacted.*)$")

PII_PATTERNS = [
    ("email address", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("UK phone number", re.compile(r"(?:\+44[\s-]?|\b0)7\d{3}[\s-]?\d{3}[\s-]?\d{3}\b")),
    ("UK National Insurance number", re.compile(r"\b[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b")),
    ("payment card number", re.compile(r"\b(?:\d[ -]?){12,18}\d\b")),
]


@dataclass
class Hit:
    kind: str
    value: str
    line: int = 0

    def masked(self) -> str:
        v = self.value
        return v[:4] + "…" + v[-2:] if len(v) > 8 else "****"


def entropy(s: str) -> float:
    if not s:
        return 0.0
    counts = {c: s.count(c) for c in set(s)}
    return -sum(n / len(s) * math.log2(n / len(s)) for n in counts.values())


def luhn(s: str) -> bool:
    d = [int(c) for c in s if c.isdigit()]
    if not 13 <= len(d) <= 19:
        return False
    total = sum(x if i % 2 == 0 else (x * 2 - 9 if x * 2 > 9 else x * 2) for i, x in enumerate(reversed(d)))
    return total % 10 == 0


def find_secrets(text: str) -> list[Hit]:
    hits: list[Hit] = []
    for n, line in enumerate(text.splitlines() or [text], 1):
        for kind, rx in SECRET_PATTERNS:
            for m in rx.finditer(line):
                hits.append(Hit(kind, m.group(0), n))
        for m in ASSIGNMENT.finditer(line):
            val = m.group(2).rstrip(",;)")
            if PLACEHOLDER.match(val) or entropy(val) < 3.0:
                continue
            if any(h.line == n and val in h.value or h.value in val for h in hits):
                continue
            hits.append(Hit(f"hard-coded {m.group(1).lower()}", val, n))
    return hits


def find_pii(text: str, allow: set[str] | None = None) -> list[Hit]:
    allow = {a.lower() for a in (allow or set())}
    hits = []
    for kind, rx in PII_PATTERNS:
        for m in rx.finditer(text):
            v = m.group(0)
            if v.lower() in allow:
                continue
            if kind == "payment card number" and not luhn(v):
                continue
            if kind == "email address" and re.search(r"@(example\.(com|org|net)|.*\.example|users\.noreply\.github\.com)$", v, re.I):
                continue
            hits.append(Hit(kind, v))
    return hits

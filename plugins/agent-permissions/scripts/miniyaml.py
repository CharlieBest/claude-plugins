"""A small, dependency-free YAML subset parser, used when PyYAML isn't installed.

Supports what agent policies need: block mappings, block sequences (including `- key: value` items),
flow lists `[a, "b"]`, flow maps `{deny: ["**"]}`, quoted and plain scalars, booleans, null, integers
and `#` comments. Anchors, multi-line strings, tags and multiple documents are not supported and
raise YAMLError rather than being guessed at.
"""
from __future__ import annotations

import json
import re


class YAMLError(ValueError):
    pass


def _strip_comment(line: str) -> str:
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def _scalar(s: str, lineno: int):
    s = s.strip()
    if not s:
        return None
    if s[0] in "[{":
        value, rest = _flow(s, 0, lineno)
        if s[rest:].strip():
            raise YAMLError(f"line {lineno}: unexpected text after {s[:rest]!r}")
        return value
    if s[0] == '"':
        if not s.endswith('"') or len(s) < 2:
            raise YAMLError(f"line {lineno}: unterminated string")
        try:
            return json.loads(s)
        except json.JSONDecodeError as e:
            raise YAMLError(f"line {lineno}: bad string {s}") from e
    if s[0] == "'":
        if not s.endswith("'") or len(s) < 2:
            raise YAMLError(f"line {lineno}: unterminated string")
        return s[1:-1].replace("''", "'")
    if s[0] in "&*!|>":
        raise YAMLError(f"line {lineno}: anchors, tags and block scalars are not supported")
    low = s.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    return s


def _flow(s: str, i: int, lineno: int):
    """Parse a flow collection or scalar starting at s[i]; return (value, index after it)."""
    while i < len(s) and s[i] == " ":
        i += 1
    if i >= len(s):
        raise YAMLError(f"line {lineno}: unexpected end of flow collection")
    ch = s[i]
    if ch == "[":
        out, i = [], i + 1
        while True:
            while i < len(s) and s[i] == " ":
                i += 1
            if i < len(s) and s[i] == "]":
                return out, i + 1
            item, i = _flow(s, i, lineno)
            out.append(item)
            while i < len(s) and s[i] == " ":
                i += 1
            if i < len(s) and s[i] == ",":
                i += 1
            elif i < len(s) and s[i] == "]":
                return out, i + 1
            else:
                raise YAMLError(f"line {lineno}: expected , or ] in flow list")
    if ch == "{":
        out, i = {}, i + 1
        while True:
            while i < len(s) and s[i] == " ":
                i += 1
            if i < len(s) and s[i] == "}":
                return out, i + 1
            key, i = _flow(s, i, lineno)
            while i < len(s) and s[i] == " ":
                i += 1
            if i >= len(s) or s[i] != ":":
                raise YAMLError(f"line {lineno}: expected : in flow map")
            value, i = _flow(s, i + 1, lineno)
            out[str(key)] = value
            while i < len(s) and s[i] == " ":
                i += 1
            if i < len(s) and s[i] == ",":
                i += 1
            elif i < len(s) and s[i] == "}":
                return out, i + 1
            else:
                raise YAMLError(f"line {lineno}: expected , or }} in flow map")
    if ch in "\"'":
        j = i + 1
        while j < len(s):
            if s[j] == "\\" and ch == '"':
                j += 2
                continue
            if s[j] == ch:
                if ch == "'" and j + 1 < len(s) and s[j + 1] == "'":
                    j += 2
                    continue
                break
            j += 1
        if j >= len(s):
            raise YAMLError(f"line {lineno}: unterminated string")
        return _scalar(s[i:j + 1], lineno), j + 1
    j = i
    while j < len(s) and s[j] not in ",]}" and not (s[j] == ":" and (j + 1 == len(s) or s[j + 1] in " ,]}")):
        j += 1
    return _scalar(s[i:j], lineno), j


def _split_key(text: str, lineno: int):
    quote = None
    for i, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == ":" and (i + 1 == len(text) or text[i + 1] == " "):
            key = _scalar(text[:i], lineno)
            return str(key), text[i + 1:].strip()
    raise YAMLError(f"line {lineno}: expected 'key: value', got {text!r}")


def _block(lines, i: int, indent: int):
    if lines[i][1].startswith("- ") or lines[i][1] == "-":
        return _seq(lines, i, indent)
    return _map(lines, i, indent)


def _seq(lines, i: int, indent: int):
    out = []
    while i < len(lines) and lines[i][0] == indent and (lines[i][1].startswith("- ") or lines[i][1] == "-"):
        _, text, lineno = lines[i]
        item = text[1:].strip()
        if not item:
            if i + 1 < len(lines) and lines[i + 1][0] > indent:
                value, i = _block(lines, i + 1, lines[i + 1][0])
            else:
                value, i = None, i + 1
            out.append(value)
            continue
        is_map = item[0] not in "[{\"'" and re.search(r":( |$)", item)
        if is_map:
            # "- key: value" starts a mapping indented to where "key" sits
            lines[i] = (indent + len(text) - len(item), item, lineno)
            value, i = _map(lines, i, lines[i][0])
        else:
            value, i = _scalar(item, lineno), i + 1
        out.append(value)
    return out, i


def _map(lines, i: int, indent: int):
    out = {}
    while i < len(lines) and lines[i][0] == indent:
        _, text, lineno = lines[i]
        if text.startswith("- "):
            raise YAMLError(f"line {lineno}: list item where a key was expected")
        key, rest = _split_key(text, lineno)
        if key in out:
            raise YAMLError(f"line {lineno}: duplicate key {key!r}")
        i += 1
        if rest:
            out[key] = _scalar(rest, lineno)
        elif i < len(lines) and lines[i][0] > indent:
            out[key], i = _block(lines, i, lines[i][0])
        elif i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("- "):
            out[key], i = _seq(lines, i, indent)
        else:
            out[key] = None
    if i < len(lines) and lines[i][0] > indent:
        raise YAMLError(f"line {lines[i][2]}: unexpected indentation")
    return out, i


def loads(text: str):
    lines = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw).rstrip()
        if not line.strip() or line.strip() == "---":
            continue
        body = line.lstrip(" ")
        if body.startswith("\t") or "\t" in line[: len(line) - len(body)]:
            raise YAMLError(f"line {n}: tabs are not allowed for indentation")
        lines.append((len(line) - len(body), body, n))
    if not lines:
        return None
    value, i = _block(lines, 0, lines[0][0])
    if i != len(lines):
        raise YAMLError(f"line {lines[i][2]}: unexpected indentation")
    return value


def load_yaml(text: str):
    """Use PyYAML if it's installed, otherwise the subset parser above."""
    try:
        import yaml  # type: ignore
    except ImportError:
        return loads(text)
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as e:  # normalise the error type
        raise YAMLError(str(e)) from e

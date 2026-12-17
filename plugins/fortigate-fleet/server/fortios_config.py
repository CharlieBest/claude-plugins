"""Parser for FortiOS configuration text (backups and `show full-configuration`)."""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field


@dataclass
class Node:
    sets: dict[str, list[str]] = field(default_factory=dict)
    edits: dict[str, "Node"] = field(default_factory=dict)
    configs: dict[str, "Node"] = field(default_factory=dict)

    def get(self, path: str) -> "Node | None":
        """get('system global') / get('firewall policy')."""
        return self.configs.get(path)

    def val(self, key: str, default: str = "") -> str:
        v = self.sets.get(key)
        return " ".join(v) if v else default


@dataclass
class Config:
    root: Node
    model: str = ""
    version: str = ""
    build: str = ""

    @property
    def hostname(self) -> str:
        g = self.root.get("system global")
        return g.val("hostname") if g else ""


HEADER = re.compile(r"#config-version=([A-Z0-9]+)-(\d+\.\d+\.\d+)-FW-build(\d+)")


def split(line: str) -> list[str]:
    try:
        return shlex.split(line, posix=True)
    except ValueError:  # unbalanced quotes in a comment etc.
        return line.split()


def parse(text: str) -> Config:
    cfg = Config(Node())
    m = HEADER.search(text[:500])
    if m:
        cfg.model, cfg.version, cfg.build = m.group(1), m.group(2), m.group(3)
    stack: list[Node] = [cfg.root]
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = split(line)
        if not parts:
            continue
        cmd = parts[0]
        if cmd == "config":
            name = " ".join(parts[1:])
            node = stack[-1].configs.setdefault(name, Node())
            stack.append(node)
        elif cmd == "edit":
            node = stack[-1].edits.setdefault(" ".join(parts[1:]), Node())
            stack.append(node)
        elif cmd in ("next", "end"):
            if len(stack) > 1:
                stack.pop()
        elif cmd == "set" and len(parts) >= 2:
            stack[-1].sets[parts[1]] = parts[2:]
        elif cmd == "unset" and len(parts) >= 2:
            stack[-1].sets.pop(parts[1], None)
    return cfg

#!/usr/bin/env python3
"""Copy lib/mcp_stdio.py into every plugin that has a server/ folder. `--check` fails if any copy differs (CI)."""

import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
src = (root / "lib/mcp_stdio.py").read_bytes()
stale = []
for server in sorted(root.glob("plugins/*/server")):
    dst = server / "mcp_stdio.py"
    if not dst.exists() or dst.read_bytes() != src:
        stale.append(str(dst.relative_to(root)))
        if "--check" not in sys.argv:
            dst.write_bytes(src)
if stale and "--check" in sys.argv:
    sys.exit("out of date (run python3 scripts/sync_lib.py): " + ", ".join(stale))
print(("updated: " + ", ".join(stale)) if stale else "all copies up to date")

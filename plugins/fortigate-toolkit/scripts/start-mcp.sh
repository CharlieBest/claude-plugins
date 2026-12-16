#!/usr/bin/env sh
# Starts the fortigate-mcp server (https://github.com/CharlieBest/fortigate-mcp).
# Looks for the binary on PATH, then in the plugin's data dir. Logs go to stderr; stdout is the MCP channel.
set -eu

CONFIG="${1:-}"
BIN="$(command -v fortigate-mcp 2>/dev/null || true)"
if [ -z "$BIN" ] && [ -n "${CLAUDE_PLUGIN_DATA:-}" ] && [ -x "$CLAUDE_PLUGIN_DATA/bin/fortigate-mcp" ]; then
  BIN="$CLAUDE_PLUGIN_DATA/bin/fortigate-mcp"
fi

if [ -z "$BIN" ]; then
  echo "fortigate-toolkit: fortigate-mcp is not installed." >&2
  echo "Install it with:  cargo install --git https://github.com/CharlieBest/fortigate-mcp" >&2
  exit 1
fi

if [ -n "$CONFIG" ] && [ -f "$CONFIG" ]; then
  exec "$BIN" "$CONFIG"
fi
exec "$BIN"   # no config: built-in demo firewall

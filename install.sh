#!/bin/sh
set -eu
here=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
current=$(git config --global --get core.hooksPath || true)
if [ -n "$current" ] && [ "$current" != "$here/githooks" ]; then
  echo "core.hooksPath is already $current: chain it into $here/githooks/dispatch first" >&2
  exit 1
fi
git config --global core.hooksPath "$here/githooks"
mkdir -p "$HOME/.local/bin"
ln -sf "$here/bin/guard" "$HOME/.local/bin/guard"
PYTHONPATH="$here" python3 -m guardrails.claude_settings "${CLAUDE_SETTINGS:-$HOME/.claude/settings.json}" "$here/bin/guard hook"
echo "guardrails installed: git hooks in $here/githooks, Claude Code hook in ${CLAUDE_SETTINGS:-$HOME/.claude/settings.json}"

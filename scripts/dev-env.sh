#!/usr/bin/env bash
# Development data must stay separate from the personal journal.
_REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
export DAYLOOK_HOME="$_REPO_ROOT/.dev_home"
export DAYLOOK_USE_MCP=0
unset _REPO_ROOT

echo "[dev-env] DAYLOOK_HOME=$DAYLOOK_HOME" >&2

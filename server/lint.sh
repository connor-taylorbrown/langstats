#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
staged="$1"  # newline-separated file list, paths relative to repo root
# Strip server/ prefix for ruff
relative=$(echo "$staged" | sed 's|^server/||')
uv run ruff check $relative
uv run vulture langstats/ tests/ vulture_whitelist.py

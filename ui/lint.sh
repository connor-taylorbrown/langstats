#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
staged="$1"  # newline-separated file list, paths relative to repo root
relative=$(echo "$staged" | sed 's|^ui/||')
npx eslint $relative

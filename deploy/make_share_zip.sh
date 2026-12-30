#!/usr/bin/env bash
# deploy/make_share_zip.sh
# ============================================================
# Usage:
# ============================================================

set -euo pipefail

repo_dir=$(cd -- "$(dirname -- "$0")/.." && pwd)
output="$repo_dir/../labgraph-share.zip"
mapfile -d '' files < <(cd "$repo_dir" && git ls-files -z --cached --others --exclude-standard)

cd "$repo_dir"
rm -f "$output"
if ((${#files[@]})); then
  zip -q "$output" "${files[@]}"
fi
bytes=$(wc -c < "$output")
printf '共有用zip: %s (%.1f MB)\n' "$output" "$(awk -v bytes="$bytes" 'BEGIN {print bytes / 1048576}')"
if ((bytes > 100 * 1048576)); then
  echo '警告: 共有用zipが100 MBを超えています' >&2
fi

#!/bin/sh
# deploy/entrypoint.sh
# ============================================================
# Usage:
# ============================================================

# DB が無いときだけシードする(起動のたびに --reset しない=データを消さない)。
# 起動時の確認(DBの利用者・LLM接続先)は features/web.py の main() が行う。
set -e
cd /app
DB="${LABGRAPH_DB:-data/labgraph.db}"
if [ ! -f "$DB" ]; then
  echo "DB が無いためシードします: $DB" >&2
  python labgraph.py seed --reset
fi
exec python labgraph.py serve

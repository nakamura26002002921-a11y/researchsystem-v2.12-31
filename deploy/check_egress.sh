#!/bin/sh
# deploy/check_egress.sh
# ============================================================
# Usage:
# ============================================================

# A8: Docker が動くマシンで実行する。
# 1) app コンテナから外部への接続が失敗する  2) proxy 経由の UI が 200 を返す
set -u
status=0
proxy_port=${LABGRAPH_PROXY_PORT:-8080}

echo "[1/2] app から外部への接続(失敗が正常)"
if docker compose exec -T app python -c "import socket; socket.create_connection(('8.8.8.8', 53), timeout=5)" >/dev/null 2>&1; then
  echo "NG: 外部へ接続できました(internal ネットワークが効いていません)"
  status=1
else
  echo "OK: 外部への接続は失敗しました"
fi

echo "[2/2] proxy 経由の UI(200 が正常)"
code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${proxy_port}/")
if [ "$code" = "200" ]; then
  echo "OK: UI が 200 を返しました"
else
  echo "NG: UI が $code を返しました"
  status=1
fi

exit "$status"

#!/bin/sh
# deploy/package_offline.sh
# ============================================================
# Usage:
# ============================================================

# オフライン梱包(管理機・ネットワークありで実行)。イメージを tar に保存する。
# モデルの重みと .env は含めない(重みは別途 models/ へコピー、.env は現地で .env.example から作成)。
# 使い方: sh deploy/package_offline.sh [出力ディレクトリ]   (既定: offline-package/)
set -eu
cd "$(dirname "$0")/.."
OUT="${1:-offline-package}"
mkdir -p "$OUT/deploy/proxy" "$OUT/docs"

NGINX_IMAGE=$(sed -n 's/^    image: \(nginx:[^ #]*\).*/\1/p' docker-compose.yml)

docker build -t labgraph-app:poc .
docker pull "$NGINX_IMAGE"
docker save -o "$OUT/labgraph-app.tar" labgraph-app:poc
docker save -o "$OUT/nginx.tar" "$NGINX_IMAGE"

# GPU を使う場合だけ vLLM イメージも梱包する(.env の VLLM_IMAGE_TAG。latest 不可)
TAG=$(sed -n 's/^VLLM_IMAGE_TAG=//p' .env 2>/dev/null | tail -1)
if [ -n "$TAG" ]; then
  docker pull "vllm/vllm-openai:$TAG"
  docker save -o "$OUT/vllm.tar" "vllm/vllm-openai:$TAG"
  echo "vllm.tar を作成しました(VLLM_IMAGE_TAG=$TAG)"
else
  echo "vllm.tar は作成しませんでした。.env に VLLM_IMAGE_TAG を設定すると GPU 用に梱包します。"
fi

cp docker-compose.yml "$OUT/"
cp deploy/proxy/nginx.conf "$OUT/deploy/proxy/"
cp deploy/check_egress.sh "$OUT/deploy/"
cp .env.example "$OUT/"
cp README.md "$OUT/"
cp docs/VERIFY.md "$OUT/docs/"
echo "完了: $OUT"
echo "受け取り側: docker load → .env 作成 → docker compose up -d(手順は README.md)"

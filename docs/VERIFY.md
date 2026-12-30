# 実機確認チェックリスト

この文書は、`offline-package/` の中から実行する場合を含め、上から順番に確認する手順です。各項目の結果欄に実行日、環境、出力の要約を書きます。モデル固有のパーサ名と版番号は、必ずモデルカードで確認してください。

## GUI が無いサーバーでの起動と確認

ブラウザのない Ubuntu サーバーでは、サーバー上で HTTP smoke test を実行し、利用者の PC から SSH トンネル経由で画面を確認します。clone 直後は次のように設定します。`.env` はコミットせず、パスワードの値を端末ログに表示しません。

```bash
git clone <リポジトリ> researchsystem-v1
cd researchsystem-v1
[ -f .env ] || cp .env.example .env
for n in SATO SUZUKI TANAKA; do
  value=$(openssl rand -hex 9)
  sed -i "s|^LABGRAPH_INITIAL_PASSWORD_$n=.*|LABGRAPH_INITIAL_PASSWORD_$n=$value|" .env
done
chmod 600 .env
docker compose up -d --build
docker compose ps
python3 deploy/smoke.py --url http://127.0.0.1:8080
sh deploy/check_egress.sh
```

`smoke.py` は標準ライブラリだけで、トップページ、静的ファイル、認証、来歴、チャットの引用、権限外 CANARY、HTTP ガードを確認します。失敗時は次を確認します。

```bash
docker compose logs app proxy
```

手元の PC からは SSH を開いたまま、次のトンネルを張ります。サーバー側で 8080 が待ち受けていない場合は `Connection refused` になります。

```bash
ssh -L 8080:127.0.0.1:8080 <ユーザー>@<ホスト>
```

その SSH セッションを開いたまま、手元の Chrome で `http://127.0.0.1:8080/` を開きます。

結果(2026-12-27、Ubuntu 22.04 x86_64、Docker 29.3.0、Compose v5.1.0、GUIなし):

```text
docker compose ps: app/proxy ともに起動
host/container smoke.py: 全8項目 OK
sh deploy/check_egress.sh: 外部接続 OK(失敗が正常)、UI OK(200)
```

## 梱包前の管理機

GPU 用の梱包を作る場合だけ、管理機のリポジトリで `.env` に `VLLM_IMAGE_TAG` を設定します。設定があると `deploy/package_offline.sh` は vLLM イメージを pull して `vllm.tar` を作成し、設定が無いと `vllm.tar` は作成しません。
梱包する機と実行する機の CPU アーキテクチャ(`uname -m`)を確認してください。異なる場合、このままのイメージは実行できないことがあります。

実行するコマンド

```bash
cd <リポジトリ>
[ -f .env ] || cp .env.example .env
# GPU 用なら .env に VLLM_IMAGE_TAG を設定
uname -m
sh deploy/package_offline.sh offline-package
ls -l offline-package/vllm.tar
```

成功の条件は GPU 用では `vllm.tar` が存在し、GPU なしではスクリプトに「vllm.tar は作成しませんでした」と表示されることです。

結果

```text
2026-12-27、Ubuntu 22.04 x86_64、Docker 29.3.0。app/proxy ともに起動し、UI は 200。
```

## Docker マシン(GPU なし)

### 1. イメージと設定を準備

実行するコマンド

```bash
cd offline-package
docker load -i labgraph-app.tar
docker load -i nginx.tar
[ -f .env ] || cp .env.example .env
# .env に3人分の初期パスワードを設定
docker compose up -d
```

成功の条件は `docker compose ps` で app と proxy が起動し、http://127.0.0.1:8080/ が開くことです。

結果

```text
2026-12-27、app から 8.8.8.8:53 への接続は失敗し、proxy 経由の UI は 200。
```

### 2. A8 外部接続と UI

実行するコマンド

```bash
sh deploy/check_egress.sh
```

成功の条件は app の外部接続が `OK`、proxy 経由の UI が `200` になることです。

結果

```text
2026-12-27、restart 後と `down`(ボリューム削除なし)→`up -d` 後に smoke.py 全8項目 OK。シード済み記録とログインを確認。
ネットワーク切断状態での起動は未検証。
```

### 3. A9 再起動とオフライン起動

実行するコマンド

```bash
docker compose restart
docker compose ps
# ネットワークを切断した状態で再度
docker compose down
docker compose up -d
```

成功の条件は再起動後もシード済みの記録とログインが残り、ネットワーク切断後も UI が開くことです。

結果

```text
未検証(サーバーに GUI がないため、SSH トンネル手順のみ確認)。
```

### 4. 画面操作

ブラウザでログインし、検索、来歴、チャット、提案の作成・承認・却下、別利用者での canary 非表示を確認します。

結果

```text
記入:
```

## GPU マシン

### 5. モデルと vLLM の準備

実行するコマンド

```bash
cd offline-package
docker load -i labgraph-app.tar
docker load -i nginx.tar
docker load -i vllm.tar
mkdir -p models
# モデルの重みを models/ にコピー
[ -f .env ] || cp .env.example .env
# LLM_MODE=openai、LLM_BASE_URL=http://llm:8000/v1、LLM_MODEL_DIR、VLLM_IMAGE_TAG、
# パーサをモデルカードに合わせて .env に設定
docker compose --profile gpu up -d
```

成功の条件は llm が起動し、app が `http://llm:8000/v1` に接続できることです。

結果

```text
2026-12-28、Ubuntu 22.04、RTX 2070 8 GiB、Ollama 0.31.2。qwen2.5:7b(4.7 GB)を取得し、ollama profile を起動。ログで CUDA/RTX 2070 を確認。
```

### 6. ツール呼び出しと評価

実行するコマンド

```bash
docker compose logs llm
printf '%s\n' '{"question":"E2で複数温度にしたのはなぜ?"}' | docker compose exec -T app python labgraph.py ask --user suzuki --workflow explain_decision
docker compose exec app python labgraph.py eval --user suzuki --out /app/data/evaluation-gpu.json
docker compose cp app:/app/data/evaluation-gpu.json ./evaluation-gpu.json
```

成功の条件は最初の JSON 出力の `tools` 配列が空でなく、モデルが少なくとも1回ツールを呼び出し、評価が終了コード 0 で完了し、`./evaluation-gpu.json` が保存されることです。`tools` が空なら評価結果に関係なくモデル設定を確認します。

結果

```text
実 LLM 評価は終了コード0、ツール呼び出し質問6/10、記録あり8問の再現率0%、誤った引用1、記録なし2/2、平均2.97秒。評価直後のGPUは5159 MiB使用、2分超後は124 MiB使用。終了後に Ollama を停止し、モック smoke.py 全8項目 OK。
```

## MCP クライアント

### 7. 読み取りと提案

Docker で配った環境では、MCP クライアントに次の stdio 設定を登録します。`<梱包先>` は `offline-package` の絶対パスに置き換えます。

```json
{"mcpServers":{"labgraph-docker":{"command":"docker","args":["compose","--project-directory","<梱包先>","exec","-T","-e","LABGRAPH_MCP_USER=suzuki","app","python","labgraph.py","mcp"]}}}
```

この Docker 経由の MCP 設定は未検証です。検索、記録取得、来歴を実行し、権限外の記録が出ないことを確認します。提案ワークフローは Web 画面から実行し、MCP が書き込みツールを持たないことも確認します。

結果

```text
記入:
```

## OpenRouter(利用者が API キーを持つ場合だけ)

OpenRouter へ送るのは架空 seed データだけにします。API キーはシェルで入力し、`.env` やチャットへ貼りません。無料モデルの入力・出力は保存・学習に使われ得ます。

```bash
read -rs LLM_API_KEY && export LLM_API_KEY
LLM_MODE=openai LLM_BASE_URL=http://llm-egress:8080/api/v1 \
LLM_MODEL=liquid/lfm-3-1.7b:free LLM_MIN_INTERVAL=3.5 \
  docker compose --profile openrouter up -d --build
docker compose exec app python labgraph.py eval --user suzuki --limit 3
docker compose --profile openrouter stop llm-egress
unset LLM_API_KEY
docker compose up -d app
```

`docker compose exec app` で `LLM_API_KEY` を表示しないこと、`docker compose logs` にキーを出さないことを確認します。OpenRouter 評価は利用者のキーが必要なため、この環境では実行しません。

### 8. 追跡評価と実 LLM 診断

`deploy/trace_eval.py` は当時のファイル名で、現在は `labgraph.py eval --trace` である。10問のツール引数・検索件数・エラー・返却 ID・引用・usage を質問ごとに保存できる。2026-12-28 の Ollama/qwen2.5:7b 診断では、オーケストレーターの検索配列処理バグを修正後も、記録あり8問の再現率は0%、誤引用0、記録なし2/2、平均3.2秒だった。検索0件フォールバック、ツール説明変更、RULES 変更は各1回ずつ試したが結果に効果がなく撤回した。Ollama は `truncated=0` で、コンテキスト切り詰めは確認されなかった。

これは調整に使った10問の診断であり、一般性能の評価ではない。最終状態では Ollama を停止し、mock 構成に戻して smoke 全8項目 OK、mock 評価は再現率100%・誤引用0・記録なし2/2、全 pytest は88件・144 subtests passを確認した。

## 2026-12-29 作業4: labgraph-verify 実機確認

`COMPOSE_PROJECT_NAME=labgraph-verify` と `LABGRAPH_PROXY_PORT=18080` を設定し、既存の
プロジェクト・コンテナ・ボリュームには触れずに確認した。初期パスワードは一時的なランダム値を
環境変数で渡し、表示・保存していない。

実行したコマンドと結果:

```text
docker compose config --quiet -> 成功
docker compose build -> 成功。labgraph-app:poc を再ビルドした
docker compose up -d -> app/proxy 起動、127.0.0.1:18080 -> proxy:8080
~/.local/bin/uv run python deploy/smoke.py --url http://127.0.0.1:18080
  -> 全8項目 OK
sh deploy/check_egress.sh (LABGRAPH_PROXY_PORT=18080)
  -> appの外部接続は失敗、proxy経由UIは200、終了コード0
```

管理者CLIで `admin-bootstrap` と `seed-domains` を実行した後、HTTPでログイン、タスク作成、
タスク状態変更、議論追加、提案作成、提案承認を行い、全て成功した。管理者CLIでバックアップを
作成し、`docker compose cp` でホストの一時領域へ取り出した。別プロジェクト
`labgraph-verify-restore` の新規DBへ復元し、E2、作成タスク、承認済み提案を確認した。

確認後、`docker compose -p labgraph-verify down -v` と
`docker compose -p labgraph-verify-restore down -v` で一時リソースを削除した。
実ブラウザ操作、GPU/vLLM、開発者以外による確認は未検証。

## 2026-12-29 作業Bの再確認

`labgraph-verify` と `labgraph-verify-restore` だけを使い、`LABGRAPH_PROXY_PORT=18080` と
シェル内のランダムな初期パスワードで確認した。`labgraph-app:poc` は再ビルドした。

```text
docker compose -p labgraph-verify config --quiet -> 成功
docker compose -p labgraph-verify build -> 成功(116.2秒、labgraph-app:pocを再作成)
docker compose -p labgraph-verify up -d -> app/proxy起動、127.0.0.1:18080
deploy/smoke.py -> 8項目すべて OK
sh deploy/check_egress.sh -> app外部接続失敗 OK、proxy UI 200 OK
admin-bootstrap / seed-domains -> 成功(users_created=4、projects_created=3、created=34、links=36)
HTTPログイン、タスク作成、状態変更、議論追加、提案作成・承認 -> すべて成功
backup -> 成功、docker compose cp -> 成功
```

復元先の新規プロジェクトへ `docker compose cp` した直後は、ファイルが `1000:1000`・`0600` で
非rootのapp(uid 10001)から読めず、restoreが「復元元の整合性を確認できません」で失敗した。
対象のバックアップファイルだけを `10001:10001` に変更して再実行し、復元に成功した。
復元DBからHTTP作成タスク(状態done)、HTTP追加議論、承認済みAI提案(origin=ai)を検索して確認した。

確認後、両プロジェクトを `down -v --remove-orphans` で片付けた。実ブラウザ、GPU/vLLM、
開発者以外による確認は未検証。

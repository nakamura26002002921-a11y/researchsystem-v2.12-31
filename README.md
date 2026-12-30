# LabGraph

研究室の記録を、権限付きの知識グラフとして扱う PoC です。データは架空の分子動力学研究室を使います。

## 管理者向けの起動

### ローカル起動

```bash
cd /Users/nakamuramashinnnosuke/Developments/lg
~/.local/bin/uv sync
[ -f .env ] || cp .env.example .env
# .env に LABGRAPH_INITIAL_PASSWORD_SATO、SUZUKI、TANAKA を設定
~/.local/bin/uv run python labgraph.py seed --reset
~/.local/bin/uv run python labgraph.py serve
```

ブラウザで http://127.0.0.1:8000/ を開きます。テストは `~/.local/bin/uv run pytest -q` で実行します。

### 管理者と利用者の管理

`seed --reset` は架空データと初期3利用者を作るだけです。既存DBを消さずに最初の管理者を決めるには、サーバーを起動したまま別の端末で次を実行します。パスワードは引数に書かず、端末の非表示入力を使います。

```bash
~/.local/bin/uv run python labgraph.py admin-bootstrap --name sato
~/.local/bin/uv run python labgraph.py user-add --user sato --name nakamura
~/.local/bin/uv run python labgraph.py user-password --user sato --name nakamura
~/.local/bin/uv run python labgraph.py project-add --user sato --project md-team
~/.local/bin/uv run python labgraph.py member-add --user sato --project md-team --name nakamura
~/.local/bin/uv run python labgraph.py user-list --user sato
~/.local/bin/uv run python labgraph.py project-list --user sato
```

管理者でない利用者には管理CLIの結果を返しません。利用者自身のパスワードは、ログイン後に画面の「パスワード変更」から変更できます。管理者の再設定や無効化では対象利用者のセッションも破棄されます。

### バックアップと復元

バックアップと復元は管理者のローカルCLIだけで行います。出力先は既存ファイルを上書きせず、ファイル権限は0600です。バックアップからセッションは除かれます。

```bash
~/.local/bin/uv run python labgraph.py backup --user sato --out data/backup-20261229.db
~/.local/bin/uv run python labgraph.py restore --from data/backup-20261229.db --db data/restored-20261229.db
```

復元先には新しいパスを指定してください。復元後は全利用者が再ログインします。

### 分野別の架空データ

標準seedを作った後、管理者で分野別データを追加できます。既存DBに管理者がまだいない場合は、先に次を1回実行します。`seed-domains` は既存DBを消さず、同じデータを再投入しても重複しません。新しい利用者のパスワードは保存時にランダム生成されるため、管理者が各自の初期パスワードを設定してください。

```bash
~/.local/bin/uv run python labgraph.py admin-bootstrap --name sato
~/.local/bin/uv run python labgraph.py seed-domains --user sato
~/.local/bin/uv run python labgraph.py user-password --user sato --name aoki
~/.local/bin/uv run python labgraph.py user-password --user sato --name ito
~/.local/bin/uv run python labgraph.py user-password --user sato --name ueno
~/.local/bin/uv run python labgraph.py user-password --user sato --name mori
```

`aoki` はゲーム開発、`ito` は数学研究、`ueno` は歴史ゼミ、`mori` は数学研究と歴史ゼミを閲覧できます。各利用者でログインし、問いを検索して決定記録の「来歴を見る」を開くと、根拠までのつながりを確認できます。

GUIのないサーバーへは、サーバー側の待受ポートを外部公開せずSSHトンネルを使います。Composeなら次のコマンドを手元のPCで実行し、SSHを開いたまま `http://127.0.0.1:8080/` をブラウザで開きます。`labgraph.py serve` を直接起動した場合は転送先とURLを8000にします。

```bash
ssh -N -L 8080:127.0.0.1:8080 <ユーザー>@<サーバー>
```

### Docker Compose

`.env` に初期パスワードを設定してから実行します。モック構成なら GPU は不要です。

```bash
[ -f .env ] || cp .env.example .env
docker compose up -d
```

GPU とローカル vLLM を使う場合は、モデルを `models/` に置き、`.env` で `LLM_MODE=openai`、`VLLM_IMAGE_TAG`、`LLM_MODEL_DIR`、パーサを設定します。Compose 内の接続先は `LLM_BASE_URL=http://llm:8000/v1` としてください。

```bash
docker compose --profile gpu up -d
```

### OpenRouter の無料モデル(明示した場合だけ)

`openrouter` profile は `llm-egress` だけが外部へ接続します。OpenRouter に送るデータは架空の seed データだけにし、API キーはファイルやチャットに保存せずシェルから渡してください。無料モデルの入力・出力は保存・学習に使われ得ます。
外部送信には `LABGRAPH_ALLOW_EXTERNAL_LLM=fictional-data-only` も必要です。送られるのは質問と、
ツールが返した記録の本文です。キーは `app` コンテナの環境変数にあるため `docker inspect` で読めます。
実データ・非公開の研究データは送らないでください。

```bash
read -rs LLM_API_KEY && export LLM_API_KEY
export LABGRAPH_ALLOW_EXTERNAL_LLM=fictional-data-only
LLM_MODE=openai LLM_BASE_URL=http://llm-egress:8080/api/v1 \
LLM_MODEL=liquid/lfm-3-1.7b:free LLM_MIN_INTERVAL=3.5 \
  docker compose --profile openrouter up -d --build
docker compose exec app python labgraph.py eval --user suzuki --limit 3
docker compose --profile openrouter stop llm-egress
unset LLM_API_KEY
docker compose up -d app
```

無料枠には回数制限があるため、まず `--limit 3` で確認します。OpenRouter を使わない通常の起動では外部通信しません。

管理機で `sh deploy/package_offline.sh` を実行すると、イメージを `offline-package/` に保存できます。GPU 用の `vllm.tar` は、管理機の `.env` に `VLLM_IMAGE_TAG` を設定した場合だけ作成されます。重みと `.env` は梱包に含まれません。研究室側では次のコマンドで受け取ったイメージを読み込みます。

```bash
cd offline-package
docker load -i labgraph-app.tar
docker load -i nginx.tar
[ -f .env ] || cp .env.example .env
# .env に seed 用の初期パスワードを設定
docker compose up -d
```

GPU を使う場合は、モデルの重みを `models/` にコピーし、vLLM のイメージも読み込んで GPU profile で起動します。

```bash
docker load -i vllm.tar
docker compose --profile gpu up -d
```

GPU 評価の結果はコンテナ内のボリュームに保存されます。ホストへ取り出す場合は `docker compose cp app:/app/data/evaluation-gpu.json ./evaluation-gpu.json` を実行します。実機でのツール呼び出し、評価、結果の取り出し、MCP 接続は [docs/VERIFY.md](docs/VERIFY.md) の順に確認してください。

### MCP

MCP は検索・取得・来歴だけを提供します。利用者を環境変数で固定します。

```bash
LABGRAPH_MCP_USER=suzuki ~/.local/bin/uv run python labgraph.py mcp
```

Claude Desktop などの設定例です。

```json
{"mcpServers":{"labgraph":{"command":"/Users/nakamuramashinnnosuke/Developments/lg/.venv/bin/python","args":["/Users/nakamuramashinnnosuke/Developments/lg/labgraph.py","mcp"],"env":{"LABGRAPH_MCP_USER":"suzuki"}}}}
```

## コードの読み方

入口は `labgraph.py` の1つです。`python3 labgraph.py --help` でコマンド一覧が出ます。上から順に読めます。

| 知りたいこと | 読む場所 |
|---|---|
| コマンドの振り分け | `labgraph.py` |
| データ操作の一覧と実行(1回=1トランザクション) | `features/commands.py` の `COMMANDS` と `execute()` |
| AI の処理の流れ | `features/agent.py` の `ask` → `orchestrate` → `run_loop` |
| Web / MCP / seed / 評価 | `features/web.py` `mcp_server.py` `seed.py` `evaluate.py` |
| 記録・来歴・提案の中身 | `lib/nodes.py` `graph.py` `proposals.py` |
| 誰が何を見られるか | `lib/access.py` |

設計原則・依存方向・実装手順は [AGENTS.md](AGENTS.md) に集約しています。

## 利用者向けの使い方

1. 管理者から受け取ったアドレスをブラウザで開き、自分のユーザー名とパスワードでログインします。
2. 検索欄に `E2 複数温度` のような短い語を入力し、結果を選びます。
3. 記録の来歴で、決定・議論・実験・結果のつながりを確認します。
4. チャットで質問すると、画面に表示できる記録だけを根拠に回答します。回答の下にある「根拠」の ID を押すと記録が開きます。
5. 次の実験を提案するワークフローでは承認待ちの提案が作られます。内容と公開範囲を確認してから承認または却下します。

## 5 分デモ

1. `suzuki` でログインし、質問例「E2で複数温度にしたのはなぜ?」をクリックします。
2. 回答の DEC と R1 の引用 ID を開き、来歴ツリーで決定の根拠を確認します。
3. ワークフロー「次の実験を提案」を選び、E2 の次の実験を質問します。
4. 承認待ち一覧で、公開範囲と `follows` のリンク先を確認します。
5. 提案を承認し、作成された記録を検索します。別タブで `tanaka` に切り替え、権限外の canary 記録が検索結果に出ないことを確認します。

## セキュリティの確認

制約と未検証項目は [docs/SECURITY.md](docs/SECURITY.md)、評価手順は [docs/EVALUATION.md](docs/EVALUATION.md)、実機確認の順序は [docs/VERIFY.md](docs/VERIFY.md) にあります。

## 現在の検証状況

- `~/.local/bin/uv run pytest -q`: **180 passed, 436 subtests passed**。
- Dockerの隔離プロジェクトで、smoke 8項目、外部通信拒否、HTTP操作、バックアップと別DBへの復元を確認済みです。
- 分野別の実LLM評価は2回実施しましたが、全分野が合格するE1は未達成です。結果と失敗分類は
  [docs/EVALUATION.md](docs/EVALUATION.md) にあります。
- 実ブラウザ、開発者以外による手順書の実行、GPU/vLLM、実MCPクライアントは未確認です。

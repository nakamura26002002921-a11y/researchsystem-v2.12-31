# 進捗記録

## 2026-12-27 引き継ぎ作業(PROMPT_QWEN.md「0. 現在の状況と今回の作業」)

### やったこと
- 作業1: `git init -b main` + ローカル git 設定 + 初期コミット。`~/.local/bin/uv sync` 成功。
  `~/.local/bin/uv run pytest -q` → **51 passed, 144 subtests passed(スキップ0)**。実装側の修正は不要だった。`uv.lock` をコミット。
- 作業2: `tests/test_concurrency.py` を追加(A: 同じ version への編集 / B-1: 承認後の却下 / B-2: 却下後の承認)。
  修正前の実行で **A と B-1 が失敗(LGError not raised)、B-2 は成功** を確認してから `lib/ops.py` を修正。
  - `update_node`: `UPDATE ... WHERE id=? AND version=?` にし、rowcount≠1 なら改訂・監査ログを書く前に 409。
  - `decide_proposal` の却下: `UPDATE ... WHERE id=? AND status='pending'` にし、rowcount≠1 なら「この提案は決定済みです」。
  - ロックファイル・サーバー側ロックは追加していない。
- 作業3: `.env` を作成(コミットしない)。`tools/seed.py --reset`(30ノード・42エッジ)→ `web/server.py` を起動し、内蔵ブラウザで確認。

### ブラウザ確認の結果(すべて実施)
- ログイン失敗 → 「ユーザー名またはパスワードが正しくありません」表示。sato でログイン成功。
- 質問例クリック → AIに質問画面へ遷移、根拠ID付き回答、「モックモード」表示あり。
- 「E2で複数温度にしたのはなぜ?」→ DEC(N-4FDF25)・R1(N-40E788)等が根拠に出て、IDクリックで記録が開く。
- ワークフロー「次の実験を提案」→ 提案が承認待ちに表示。公開範囲(自分のみ / internal)とつながる先(follows → N-4FDF25)が表示される。
  承認 → 記録 N-C34E42 が作成され検索に出る。2件目の提案を却下 → 記録は作られない(検索結果は承認済みの1件のみ)。
- sato で CANARY-PRIVATE-001(N-9E16E4)を検索・表示 → ログアウト → tanaka でログイン →
  DOM全体に CANARY / N-9E16E4 / 私的ノート / sato / 承認済みノードの残存なし。「戻る」でも出ない(SPAのためアプリ前の空白ページに戻るだけ)。
- tanaka で CANARY 検索 → 「一致する記録はありませんでした」。私的ノートも出ない。
- 別タブで sato に切り替え → 古いタブ(tanaka)は focus / visibilitychange 時の `/api/me` 再確認で再読み込みされる。
  内蔵ブラウザのタブ切り替えでは focus イベントが自動発火しなかったため、`window.dispatchEvent(new Event('focus'))` で発火させて確認した(ハンドラの動作は確認済み。実ブラウザのイベント発火自体は未検証)。
- コンソールエラーなし。ブラウザ確認で不具合は見つからず、web 側の変更なし。

### 実行したコマンドと結果
- `~/.local/bin/uv sync` → 成功(fastapi・uvicorn・openai・pytest 等を導入)
- `~/.local/bin/uv run pytest tests/test_concurrency.py -q`(修正前)→ 2 failed, 1 passed
- `~/.local/bin/uv run pytest -q`(修正後・最終)→ **54 passed, 144 subtests passed**

### 未解決・未検証
- 実LLM接続(`LLM_MODE=openai`)/ MCP サーバー / Docker は未着手(今回の作業外)。
- 別タブ切り替えの「実ブラウザでの focus イベント自動発火」は内蔵ブラウザの制約で未検証(上記)。

## 2026-12-27 引き継ぎ(2回目): 作業Aの仕上げ(作業1〜3)

### やったこと
- 作業1(開始前の確認): `git status` → 未コミットは `PROMPT_QWEN.md` のみ(破棄せず保持)。
  ポート 8000 にサーバーは無し。`~/.local/bin/uv run pytest -q` → **67 passed, 144 subtests passed**。
  作業Aの6項目(コミット `8d2c668`〜`dfbcb72`)は実装済みのためやり直していない。
  - A1: 提案一覧にリンク先の題名(表示のみ・非保存) / A5: import_key 省略時は保持
  - A2: LLM送信前の監査記録(tools/log_llm_send.py) / A3: LLM例外は1回再試行・2連続失敗で502
  - A4: 起動時の確認(初期パスワード未設定・外部LLM接続先は拒否、restricted 緩和は警告)
  - A6: A5テストを config/ 一時コピー+LABGRAPH_CONFIG_DIR 方式に書き換え
- 作業2(StartupChecks の単独実行): `tests/test_web.py` の `StartupChecks.check` を修正。
  テスト用初期パスワード3つ(`tests.base.PASSWORDS`)を先に設定し `overrides` を重ねる。
  さらに `lib.config.ROOT` を `.env` の無い一時ディレクトリに差し替えて `check_startup` を呼ぶ
  (`web.server` の import は本来の ROOT で先に行う。StaticFiles の mount があるため)。
  `check_startup` と `.env` は変更していない。
  - 修正前の再現: パスワード環境変数を消し `lib.config.ROOT` を空ディレクトリにした状態で
    `pytest tests/test_web.py -k StartupChecks` → 指示どおり `test_private_llm_address_is_allowed` と
    `test_restricted_agent_cap_warns` の2件が「初期パスワードが未設定」の SystemExit で失敗。
  - 修正後: 同じ条件で **4 passed**、通常条件でも **4 passed**。全体で **67 passed, 144 subtests passed**。
- 作業3(A-1 のブラウザ確認): サーバーを起動し直し、内蔵ブラウザで suzuki がログイン →
  ワークフロー「次の実験を提案」で「E2 の次の実験を提案して」を送信 → 提案 P-4D7680 が作成され、
  承認待ちに「つながる先: **follows → DEC 決定: 複数温度・反復3本に変更 (N-4FDF25)**」と
  題名+ID が表示されることを確認(スクリーンショット取得・コンソールエラーなし)。
  公開範囲「自分のみ / internal」も表示。確認後サーバーは停止(ポート 8000 解放済み)。
  提案 P-4D7680 は承認せず pending のまま残した(確認用のため)。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q`(作業1)→ 67 passed, 144 subtests passed
- `~/.local/bin/uv run pytest tests/test_web.py -k StartupChecks -q`(修正前・.env 無し相当)→ 2 failed, 2 passed
- 同上(修正後・.env 無し相当 / 通常)→ 4 passed / 4 passed
- `~/.local/bin/uv run pytest -q`(作業2の最終確認)→ **67 passed, 144 subtests passed**

### 作業4: Phase 5(MCP と監査ログ)
- `~/.local/bin/uv add "mcp>=2,<3"` → **mcp 2.4.1** を導入。
- 書く前にインストール済みソースで API を確認: `mcp/server/__init__.py` で `MCPServer` の公開を確認し、
  `mcpserver/server.py` の `__init__` / `tool()` デコレータ / `run(transport="stdio")`、
  クライアント側 `stdio_client(StdioServerParameters)` / `ClientSession.initialize/list_tools/call_tool`、
  `Tool.input_schema` / `CallToolResult.content` を読んでから実装(推測では書いていない)。
- `mcp_server/server.py` を新規作成(ディレクトリ名はライブラリと衝突しない `mcp_server`)。
  - 読み取り専用3ツール `search_nodes` / `get_node` / `trace_provenance`。`tools/*.py` を `--channel mcp` でサブプロセス実行。
    権限判定・SQL は書いていない。監査ログは tools 側が channel=mcp で記録する。
  - 利用者は `LABGRAPH_MCP_USER`(未設定なら起動拒否)。ツールの引数に user / channel / db は無い。
  - 結果は `{"data_not_instructions": true, "result"|"error": ...}` の JSON テキスト。
  - `LABGRAPH_MCP_MAX_SENSITIVITY=restricted` のとき起動時に stderr で警告。標準出力は MCP 通信専用。
- `tests/test_mcp.py` を新規作成(7テスト)。stdio で実サーバーに接続して確認:
  3ツールのみ・引数に user/channel/db なし / data_not_instructions と検索→取得→来歴 /
  **A7**: suzuki(所属)でも CANARY-RESTRICTED-002 は検索・取得とも返らず、不存在と同一の 404・同一文言 /
  引数での利用者なりすまし不可 / restricted 明示許可時のみ返却+起動警告 /
  LABGRAPH_MCP_USER 未設定で起動拒否(stdout 空) / 監査ログに channel=mcp が残り本文・題名は残らない。
- `README.md` に MCP サーバーの起動方法とクライアント設定例を追記。

### 実行したコマンドと結果(作業4)
- `~/.local/bin/uv add "mcp>=2,<3"` → mcp==2.4.1 ほか13パッケージ導入
- `~/.local/bin/uv run pytest tests/test_mcp.py -q` → **7 passed**(初回から成功)
- `~/.local/bin/uv run pytest -q`(最終)→ **74 passed, 144 subtests passed**

### 未解決・未検証
- 実LLM接続(`LLM_MODE=openai`)/ Docker(Phase 6)は未着手(今回の作業外)。
- MCP の実クライアント(Claude Desktop 等)との接続は未検証(テストは mcp ライブラリのクライアントで実施)。
- `PROMPT_QWEN.md` の未コミット変更は利用者のものとしてそのまま保持(コミットしていない)。

## 2026-12-27 Phase 6 作業1〜4

### やったこと
- 作業1: Git 状態を確認し、`~/.local/bin/uv run pytest -q` を実行して **76 passed, 144 subtests passed** を確認。
- 作業2: Compose の `llm` サービスに設定未指定時の仮値を追加し、`.env.example` に vLLM 設定と Compose 内の `LLM_BASE_URL` を追記。README の GPU 手順を `LLM_MODE=openai` と `docker compose --profile gpu up -d` に更新。
- 作業3: `deploy/evaluate.py` は `LABGRAPH_DB` を子プロセス環境で渡すよう修正。正解を `tanaka:r5` と `suzuki:r2` に修正し、エラー発生時の終了コードを1に変更。シード DB のモック評価テストを追加。
- 作業4: README に管理者手順、利用者向け手順、5分デモ、MCP 設定を追加。`docs/SECURITY.md` と `docs/EVALUATION.md` を更新。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **78 passed, 144 subtests passed**
- シード済み一時 DB で `~/.local/bin/uv run python deploy/evaluate.py --user suzuki --db <db>` → **終了コード0、10問成功、再現率100%、誤引用0、「記録なし」2/2**
- Docker コマンドの有無を確認 → `docker` はこの環境に無く、実コンテナは未検証

### 未解決・未検証
- Docker Compose の実起動、A8 のコンテナ外部接続確認、GPU/vLLM、実 LLM、実 MCP クライアント、実ブラウザは未検証。

## 2026-12-27 Phase 6 仕上げ

### やったこと
- 開始前に Git 状態と履歴を確認し、pytest を実行して **78 passed, 144 subtests passed** を確認。
- `.env.example` の vLLM 設定と Compose 内の `LLM_BASE_URL=http://llm:8000/v1` を確認。
- `deploy/package_offline.sh` が README.md も梱包するよう修正。
- README に `docker load -i` の各手順、GPU 用の `vllm.tar` と `docker compose --profile gpu up -d` を追記。
- README の根拠 ID の説明を実画面の動作に合わせて修正。
- `docs/SECURITY.md` のブラウザ検証状況を、内蔵ブラウザでの確認結果に合わせて更新。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **78 passed, 144 subtests passed**
- `grep -n "VLLM\\|LLM_MODEL_DIR\\|llm:8000" .env.example` → 4つの vLLM 設定と Compose 用 URL を確認

### 未解決・未検証
- Docker Compose の実起動、A8 のコンテナ外部接続確認、GPU/vLLM、実 LLM、実 MCP クライアントは未検証。

## 2026-12-27 Docker 実機確認と HTTP smoke test

### やったこと
- 作業1: Ubuntu 22.04 x86_64、Docker 29.3.0、Compose v5.1.0 で診断。未起動の原因は `.env` 不在による必須パスワード変数の Compose 展開失敗だった。Docker 権限はサンドボックス外で確認できた。
- 作業2: `.env.example`、`.gitignore`、`.dockerignore` の不足を補い、ランダムな初期パスワードを `.env` に生成(`600`、値は記録しない)。`docker compose up -d --build` で app/proxy を起動した。
- 作業3: 標準ライブラリのみの `deploy/smoke.py` を追加。静的ファイル、認証、来歴、チャット引用、CANARY 非表示、Host/Content-Type/Cache-Control/ログアウト/ソース配信ガードを確認する。`tests/test_smoke.py` に空きポートの実サーバー成功と誤パスワード終了コード1のテストを追加した。
- 作業4: コンテナ内とホスト経由の smoke、A8、restart、`down`(ボリューム削除なし)→`up -d` 後の A9 を実行した。外部接続は失敗し、UI は 200。データとログインは保持された。
- `.env.example` の inline comment が直接起動テストで値に混入する問題を修正し、設定値とコメントを別行にした。

### 実行したコマンドと結果
- `docker compose up -d --build` → app/proxy 起動、`127.0.0.1:8080` のみ待受、`curl` は `200`
- `docker compose exec -T app python deploy/smoke.py` → **全8項目 OK**
- `$HOME/.local/bin/uv run python deploy/smoke.py --url http://127.0.0.1:8080` → **全8項目 OK**
- `sh deploy/check_egress.sh` → 外部接続 **OK(失敗)**、UI **OK(200)**
- `docker compose restart` → smoke **全8項目 OK**
- `docker compose down` → `docker compose up -d` → smoke **全8項目 OK**
- `$HOME/.local/bin/uv run pytest tests/test_smoke.py -q` → **2 passed**

### 未解決・未検証
- GUI 操作、ネットワーク切断状態での起動、GPU/vLLM、実 LLM、MCP クライアントは未検証。

## 2026-12-27 実機確認前の Mac 準備

### やったこと
- `.env.example` の実物を確認し、vLLM 設定4項目と Compose 用 URL を確認。`VLLM_IMAGE_TAG` はモデルカードで確認した版を指定する説明に修正。
- `LLM_MODE=openai` の標準ライブラリ HTTP スタブ結合テストを追加。ツール呼び出し、引用付き回答、履歴、壊れた JSON 引数の正規化、プロキシ無視、302/307 の転送先非到達を確認。
- シード失敗と例外の再現テストを追加し、DB・WAL・SHM を失敗時に削除するよう修正。`--reset` なしの既存 DB は削除しない。
- `deploy/evaluate.py` に結果 JSON 保存(`--out` と既定ファイル名)を追加。本文、記録本文、パスワード、API キーは保存しない。評価テストを追加。
- `docs/VERIFY.md` を作成し、Docker、GPU、MCP の実機確認手順と結果欄を追加。オフライン梱包に `README.md`、`docs/VERIFY.md`、`deploy/check_egress.sh` を含めるよう修正。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **83 passed, 144 subtests passed**
- `wc -l .env.example` → `28 .env.example`
- `grep -n "VLLM\\|LLM_MODEL_DIR\\|llm:8000" .env.example` → vLLM 設定4項目と `llm:8000` を確認
- `git show HEAD:.env.example | grep -c VLLM` → `3`
- `~/.local/bin/uv run pytest tests/test_llm_openai.py tests/test_seed_failure.py tests/test_evaluate.py -q` → **6 passed**

### 未解決・未検証
- HTTP スタブは実 LLM や vLLM ではありません。実 LLM、Docker、GPU/vLLM、実 MCP クライアントは未検証です。

## 2026-12-27 VERIFY 手順の修正と評価の小修正

### やったこと
- `deploy/package_offline.sh` が `VLLM_IMAGE_TAG` の有無と `vllm.tar` の作成結果を表示するよう修正。
- `README.md` と `docs/VERIFY.md` に GPU 梱包条件、評価 JSON の `docker compose cp`、ツール呼び出し確認、Docker 配布時の MCP 設定を追加。
- `deploy/evaluate.py` の JSON に質問ごとのツール名と `llm_calls`、ツール呼び出し質問数を追加。
- 「記録なし」の質問がエラーになった場合、記録あり質問の再現率平均から除外するよう修正。
- 302 と 307 の両方を確認するテストを追加。シード失敗テストは初期パスワード環境変数を元に戻すよう修正。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **84 passed, 144 subtests passed**
- `~/.local/bin/uv run pytest tests/test_llm_openai.py tests/test_seed_failure.py tests/test_evaluate.py -q` → **7 passed**
- `sh -n deploy/package_offline.sh deploy/check_egress.sh` → 成功
- `git diff --check` → 成功

### 未解決・未検証
- Docker、GPU/vLLM、実 LLM、実 MCP クライアントは未検証。Docker 経由の MCP 設定は手順を追加しただけで、実機確認はしていません。

## 2026-12-27 オフライン梱包手順の修正

### やったこと
- `deploy/package_offline.sh` のアプリビルドを `docker build -t labgraph-app:poc .` に変更。Compose の必須環境変数展開を経由しないようにした。
- 偽 Docker を一時リポジトリで実行する回帰テストを追加。`compose build` を呼ばず、アプリイメージをビルド・保存し、`docs/VERIFY.md` と `deploy/check_egress.sh` を梱包することを確認。
- README と VERIFY の `.env` コピーを `[ -f .env ] || cp .env.example .env` に変更し、既存設定を上書きしないようにした。
- VERIFY に梱包・実行機の `uname -m` 確認を追加。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **85 passed, 144 subtests passed**
- `~/.local/bin/uv run pytest tests/test_package_offline.py -q` → **1 passed**
- `grep -n "cp \\.env" README.md docs/VERIFY.md` → 6箇所すべて安全な条件付きコピー
- `sh -n deploy/package_offline.sh deploy/check_egress.sh` → 成功
- `git diff --check` → 成功

### 未解決・未検証
- Docker がこの Mac に無いため、実際の `docker build`、Compose 起動、GPU/vLLM、実 LLM、実 MCP クライアントは未検証。
- 内蔵ブラウザでの focus ハンドラは確認済みですが、別タブ切り替え時の focus イベント自動発火は未検証。

## 2026-12-27 仕上げ作業の再確認

### やったこと
- `git status` と直近ログを確認し、既存の仕上げ変更が反映済みであることを確認。
- pytest、`.env.example` の指定 grep、オフライン梱包スクリプトと README の要件を再確認。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **78 passed, 144 subtests passed**
- `grep -n "VLLM\\|LLM_MODEL_DIR\\|llm:8000" .env.example` → 指定4設定と `llm:8000` を確認
- `rg` で `README.md` の `docker load -i`、`vllm.tar`、`--profile gpu`、根拠 ID の説明、`docs/SECURITY.md` のブラウザ状況を確認

### 未解決・未検証
- Docker Compose の実起動、A8 のコンテナ外部接続確認、GPU/vLLM、実 LLM、実 MCP クライアントは未検証。

## 2026-12-27 再開確認

### やったこと
- `PROMPT_QWEN.md` と進捗、Git 状態を確認。Phase 6 の今回の作業範囲は完了済みで、作業ツリーは clean だった。
- `uv` の既定キャッシュが読み取り専用だったため、`UV_CACHE_DIR=/tmp/labgraph-uv-cache` を指定して再実行した。
- サンドボックス内ではローカル HTTP スタブの bind が拒否されたが、サンドボックス外で同じテストを再実行した。

### 実行したコマンドと結果
- `UV_CACHE_DIR=/tmp/labgraph-uv-cache ~/.local/bin/uv run pytest -q` → **87 passed, 144 subtests passed**
- `sh -n deploy/package_offline.sh deploy/check_egress.sh` → 成功
- `git status --short` → 変更なし

### 未解決・未検証
- これまでの記録どおり、GPU/vLLM、実 LLM、実 MCP クライアント、ネットワーク切断状態での起動、GUI 操作は未検証。

## 2026-12-27 SSH/Docker 環境での A8・A9 再確認

### やったこと
- 新しい SSH 実行環境で `id` と `docker ps` を確認。`docker` 補助グループが有効で、LabGraph の `app/proxy` と別用途のコンテナが稼働していた。別用途のコンテナは操作していない。
- `.env` は既存ファイルを保持し、権限を `600` に設定。初期パスワード変数名3つだけを確認し、値は表示していない。
- `docker compose up -d --build` は新イメージの最終ビルドステップで約1分進まなかったため、稼働中の既存 LabGraph コンテナを維持してビルド処理だけ中断した。その後 `docker compose up -d` で既存イメージから再作成した。
- A8、A9 を再確認した。`down` には `-v` を付けていない。

### 実行したコマンドと結果
- `id` / `docker ps` → `docker` グループ有効、LabGraph `app/proxy` は稼働中
- `docker compose exec -T app python deploy/smoke.py` → **全8項目 OK**
- `~/.local/bin/uv run python deploy/smoke.py --url http://127.0.0.1:8080` → **全8項目 OK**
- `sh deploy/check_egress.sh` → 外部接続は失敗して **OK**、UI は **200**
- `docker compose restart` 後の smoke → **全8項目 OK**
- `docker compose down` → `docker compose up -d` 後の smoke → **全8項目 OK**。`app/proxy` は `Up`、待受は `127.0.0.1:8080` のみ
- `git ls-files | grep -E '(^|/)\.env$|^data/|__pycache__'` → 出力なし
- `git status --short` → 変更なし(進捗追記前)

### 未解決・未検証
- ネットワーク切断状態での起動、GUI 操作、GPU/vLLM、実 LLM、実 MCP クライアントは未検証。

## 2026-12-27 PROMPT_QWEN 作業1・2の再確認

### やったこと
- `AGENTS.md`、`PROMPT_QWEN.md`、`docs/PROGRESS.md`、`docs/DECISIONS.md`、`docs/VERIFY.md`、`docs/EVALUATION.md` を確認した。
- Git/Docker/MCP/評価関連はすべて追跡済みで、未追跡ファイルはなかった。利用者の `PROMPT_QWEN.md` 変更は保持した。
- `.gitignore` と `.dockerignore` に `.codex/`、`.aws/`、`.agents/` を追加した。
- app イメージを plain build で再確認した。Dockerfile 最終 RUN の `chown -R /app` に **108.5秒**かかったが、その後ビルドは成功した。ネットワーク待ちではない。
- ビルド後に `docker compose up -d` と smoke test を実行した。
- GPU/ローカル LLM は読み取りだけ調査し、起動・設定変更はしていない。

### 実行したコマンドと結果
- `UV_CACHE_DIR=/tmp/labgraph-uv-cache ~/.local/bin/uv run pytest -q` → **87 passed, 144 subtests passed**
- `timeout 900 docker compose build --progress=plain app 2>&1 | tail -30` → **成功**。`RUN useradd ... chown -R /app ...` が108.5秒、イメージ export 完了
- ビルド後 `docker compose exec -T app python deploy/smoke.py` → **全8項目 OK**
- ホストから `~/.local/bin/uv run python deploy/smoke.py --url http://127.0.0.1:8080` → **全8項目 OK**
- GPU → NVIDIA GeForce RTX 2070、総量8192 MiB、使用124 MiB、空き7655 MiB。compute apps は空
- `~/models` → `gemma-4-E4B-it-Q4_K_M.gguf`(約4.98 GB)、`qwen2.5-14b-instruct-q5_k_m.gguf`(約10.5 GB、分割ファイルあり)
- Ollama → `/usr/local/bin/ollama` はあるが、`ollama list` はサーバー未起動エラー。`/api/tags` も応答なし
- vLLM/Ollama の Docker イメージ → 該当なし
- `docker compose --profile gpu config` → vLLM は `CONFIGURE_VLLM_TAG` / `CONFIGURE_MODEL_DIR` の未設定プレースホルダー

### 作業2の判断
- 案A(Compose の vLLM)を推奨する。app と LLM が internal network 内で完結し、ホスト公開や Compose の到達経路変更が不要なため。ただし、利用者がモデルカード対応の固定 vLLM タグ、Hugging Face 形式のモデルディレクトリ、tool/reasoning parser、GPU 使用量を決めるまで起動しない。
- 案B(Ollama)は現状非推奨。Ollama サーバーが停止しており、app は internal network のためホスト Ollama に直接到達できない。中継やネットワーク変更が必要で、外部流出防止の追加検証も要る。
- 既存の GGUF は vLLM でそのまま使えると判断できず、モデルカードと vLLM 対応形式を要確認。RTX 2070 8 GiB では Qwen 14B量子化(ファイル約10.5 GB)は現状のまま載らない。GROMACS と共有する場合の `--gpu-memory-utilization` は、実モデルの必要量を確認するまで決められず、仮に試す場合も低い値からの測定が必要。

### 未解決・未検証
- 実 LLM/vLLM の起動、ネットワーク切断状態、GUI 操作、実 MCP クライアントは未検証。
- 利用者の決定待ち: 使用モデル、固定 vLLM イメージタグ、GPU 使用上限(GB)、GROMACS と同時実行するか。

## 2026-12-28 Ollama 実 LLM 検証

### やったこと
- ホスト Ollama は 0.31.2。`ollama/ollama:0.31.2` を pull して固定タグを確認した。イメージ版で `OLLAMA_KEEP_ALIVE`、`OLLAMA_MAX_LOADED_MODELS`、`OLLAMA_NUM_PARALLEL`、`OLLAMA_CONTEXT_LENGTH`、`OLLAMA_NO_CLOUD` の設定名を確認した。
- `ollama` profile を Compose に追加した。`internal` ネットワークのみ、GPU予約あり、`./models/ollama:/models`、`restart: no`、モデル保持2分・同時ロード1・並列1・コンテキスト8192・クラウド無効とした。既存の vLLM `gpu` profile は変更していない。
- `.env` は変更せず、`OLLAMA_IMAGE_TAG=0.31.2` は inline 環境変数で指定した。通常利用時は `.env` にこの行を追加する必要がある。
- ホストの一時 Ollama を 127.0.0.1:11435 で起動し、`qwen2.5:7b`(4.7 GB)を `models/ollama` に取得した。取得後、一時プロセスは停止した。
- GPU 条件を確認して Ollama を起動し、suzuki/tanaka の質問、10問評価、GPU 解放、モック復帰を実施した。他の Docker コンテナは操作していない。

### 実行したコマンドと結果
- `ollama --version` → クライアント **0.31.2**。`docker pull ollama/ollama:0.31.2` → 成功
- `OLLAMA_HOST=127.0.0.1:11435 ollama list` → `qwen2.5:7b`、**4.7 GB**
- GPU 起動前: 空き **7655 MiB**、計算プロセスなし
- Ollama 起動後: `ollama list` にモデル表示、ログに CUDA / RTX 2070、`OLLAMA_NO_CLOUD=true`、コンテキスト8192を確認
- suzuki 質問 → `tools=[search_nodes]`、`citations` 2件、`unverified=[]`、LLM往復2回
- tanaka 質問 → `tools=[search_nodes]`、`citations` 3件、`unverified=[N-N]`。出力に CANARY はなかった
- `deploy/evaluate.py` → 終了コード0。再現率 **0%**、誤引用 **1**、記録なし **2/2**、ツール呼び出し **6/10**、平均 **2.97秒**、合計 **29.69秒**、エラー0
- 評価直後 GPU → **5159 MiB使用 / 2621 MiB空き**、`llama-server` 5032 MiB
- 2分超後 GPU → **124 MiB使用 / 7655 MiB空き**、計算プロセスなし。モデル解放を確認
- `docker compose stop ollama` → 成功。モック復帰後 `docker compose exec -T app python deploy/smoke.py` → **全8項目 OK**

### 未解決・未検証
- 実 LLM の品質は再現率0%だった。別モデルを試すか、vLLM を試すかは未決定。
- ブラウザ画面操作、ネットワーク切断状態、実 MCP クライアントは未検証。

## 2026-12-28 PROMPT_QWEN 作業3: 追跡評価と原因診断

### やったこと
- `docker-compose.yml` の `OLLAMA_IMAGE_TAG` を未設定時 `0.31.2` にする既定値へ変更し、未設定でも `docker compose config -q` が成功するテストを追加した。
- `deploy/trace_eval.py` を追加し、10問のツール呼び出し、引数、検索件数、エラー、返却 ID、引用、未確認引用、正解 ID、usage を質問ごとに保存するようにした。
- OpenAI互換応答の usage 記録を追加した。
- 実 LLM の検索結果が配列で返ることに合わせ、オーケストレーター内部の結果処理を正規化した。検索の権限判定・返却形式は変更していない。
- 検索0件フォールバック、ツール説明変更、RULES 変更を順に試したが、いずれも再現率に効果がなく撤回した。

### 実行したコマンドと結果
- `docker compose config -q`（`OLLAMA_IMAGE_TAG` なし） → 成功。専用テストを含む関連テスト **33 passed**。
- `docker compose --profile ollama up -d ollama` と `qwen2.5:7b` の追跡評価 → 配列処理バグを確認・修正。修正後の実 LLM 評価は再現率 **0%**、誤引用 **0**、記録なし **2/2**、平均 **3.2秒**、合計 **31.5秒**。
- `trace_eval.py` の分類 → ツールなし2、検索0件1、ツールエラー2、返却済み未引用1、未返却1、成功1、記録なし2。`N-N` なし。
- Ollama ログ → `truncated=0`。コンテキスト切り詰めなし。
- `docker compose stop ollama` 後 `docker compose exec -T app python deploy/smoke.py` → 起動待ち後 **全8項目 OK**。
- `docker compose exec -T app python deploy/evaluate.py --user suzuki --out /app/data/evaluation-mock-final.json` → mock の再現率 **100%**、誤引用 **0**、記録なし **2/2**。
- `UV_CACHE_DIR=/tmp/labgraph-uv-cache ~/.local/bin/uv run pytest -q`（localhostソケットのため権限付き） → **88 passed, 144 subtests passed**。

### 未解決・未検証
- 実 LLM の記録質問の再現率は0%。別モデル/vLLMの比較、GUI操作、ネットワーク切断状態、実MCPクライアントは未検証。

## 2026-12-28 PROMPT_QWEN 作業1〜4: 同一実行の追跡評価

### やったこと
- `trace-eval-before.json` を確認し、`AttributeError: 'list' object has no attribute 'get'` は変更前の製品コード `agent/orchestrate.py` 148行目の `result.get(...)` で発生していた。したがって検索結果配列の内部正規化は撤回していない。
- `deploy/evaluate.py` に `score_result` / `summarize_scores` を追加し、`trace_eval.py` と採点・集計を共有した。trace JSON に質問別再現率、不足ID、正解ID、同一summary、実行コミットを追加し、画面にもsummaryを表示するようにした。
- Composeテストは `docker` が無い環境ではskipするようにした。mock traceと通常評価のsummary一致テストを追加した。
- `docker compose build app` 後にappを再作成し、ホストとコンテナの `agent/orchestrate.py` / `deploy/trace_eval.py` のSHA-256一致を確認した。
- 実LLM traceを同じ条件で2回実行した。両回の質問別再現率は `[0,0,0,0,0,0,0,0,1,1]` で一致し、記録あり8問の平均は両回とも **0%**、誤引用 **0**、記録なし **2/2**、エラー **0**。

### 実行したコマンドと結果
- `docker compose build app` → 成功。最終 `chown -R /app` は **123.5秒**。
- ホスト/コンテナ `sha256sum` → `agent/orchestrate.py` は `dcd0c283...36547cc`、`deploy/trace_eval.py` は `1d79e3ca...a06489` で一致。
- GPU起動前確認 → 空き **7655 MiB**、計算プロセスなし。
- `trace_eval.py --commit a57f0bc` 1回目 → 再現率 `[0,0,0,0,0,0,0,0,1,1]`、平均 **0%**、合計 **25.6秒**。
- 同コマンド2回目 → 再現率 `[0,0,0,0,0,0,0,0,1,1]`、平均 **0%**、合計 **24.3秒**。
- `docker compose cp app:/app/data/trace-eval-run2.json ./trace-eval-latest.json` → **`trace-eval-latest.json` を保存**。
- `docker compose stop ollama`、mockへ復帰後 `docker compose exec -T app python deploy/smoke.py` → **全8項目 OK**。
- `UV_CACHE_DIR=/tmp/labgraph-uv-cache ~/.local/bin/uv run pytest -q` → **89 passed, 144 subtests passed**。

### 未解決・未検証
- 実LLMのQ1〜Q8は再現率0%。JSONからは、検索結果に正解を含むが引用しない、検索0件、ツールエラー、正解未返却、ツール未呼び出しが確認できるが、LLMの選択理由は分からない。
- 別モデル/vLLM、GUI操作、ネットワーク切断状態、実MCPクライアントは未検証。

## 2026-12-28 トップダウン化のレビューと取り込み

- パッチ、`AGENTS.md` 改定案、`docs/ADDING_CODE.md` を取り込んだ。
- 修正: `LAYERS` の上下の説明、`__import__` の検出、`app.mount` を `features/web.py` の末尾へ移動、`AGENTS.md` の実行例。
- 確認: pytest 全件成功、モック評価 100% か 88%(Q8 が実行ごとに揺れる。取り込み前の版でも同じ)、`deploy/smoke.py` 全項目 OK。追加例4つはコピー上で実装して成功。
- 未検証: Docker イメージのビルドと起動、実 LLM。

## 2026-12-28 PROMPT_QWEN「検索結果に根拠を添える」

### やったこと
- `features/agent_evidence.py` を追加し、検索0件時の数字・英字境界の空白リトライと、上位3件の `trace(why, depth=2, channel=agent)` を実装した。
- 検索結果の配列は変えず、LLM向けツール結果に本文を含まない `related(id/title/type/via/from)` を追加した。
- `related` の記録IDを引用検証と会話の `source_ids` に含め、来歴結果は重複排除した。権限判定は既存の `execute()` 経路に任せ、canary を返さないことをテストした。
- `tests/test_architecture.py` と `docs/ARCHITECTURE.md` に新しい部品モジュールを登録し、`docs/DECISIONS.md` と `docs/EVALUATION.md` を更新した。

### 実行したコマンドと結果
- `UV_CACHE_DIR=/tmp/labgraph-uv-cache ~/.local/bin/uv sync` → 成功。
- `UV_CACHE_DIR=/tmp/labgraph-uv-cache ~/.local/bin/uv run pytest -q` → **99 passed, 144 subtests passed**。
- 一時DBで `labgraph.py seed --reset` → 30ノード、42エッジ。
- 一時DBで `labgraph.py eval --user suzuki`(mock) → 再現率 **100%**、誤引用 **0**、記録なし **2/2**、エラー **0**。
- `nvidia-smi` → NVIDIA driver に接続できず、実LLM評価は **未検証**。

### 未解決・未検証
- この時点では実LLM(Ollama)評価は未検証だったが、後続の「実LLM trace 評価」で実施した。

## 2026-12-28 実LLM trace 評価

### やったこと
- GPU の空き **7655 MiB**、計算プロセスなしを確認した。
- 外部通信可能な一時 Ollama コンテナで `qwen2.5:7b`(4.7 GB)を `models/ollama` に取得し、取得後に一時コンテナを削除した。
- Compose の Ollama profile で10問の trace 評価を実行し、`trace-eval-latest.json` を回収した。モデル未配置で404になった先行実行は評価に含めていない。
- 評価後に Ollama を停止し、app を `LLM_MODE=mock` に戻した。GPU は **7655 MiB free** に戻った。

### 実行したコマンドと結果
- `docker compose exec ollama ollama list` → `qwen2.5:7b` / **4.7 GB**。
- `docker compose exec app python labgraph.py eval --trace ...` → 記録あり8問の再現率 **31%**、誤引用 **0**、記録なし **2/2**、エラー **0**、平均 **4.15秒**、合計 **41.51秒**。
- 質問別再現率 → `[1, 0, 0.5, 1, 0, 0, 0, 0]`。

### 未解決・未検証
- Q2/Q6 はモデルが題名をそのまま来歴ツールへ渡し、Q7/Q8 は検索ツールを呼ばなかった。追加調整は次の指示待ち。

## 2026-12-28 OpenRouter 中継・agent 失敗削減

### やったこと
- `llm-egress` Compose profile と nginx 中継を追加した。通常の app は `internal` のみで、明示的な `openrouter` profile のときだけ外部へ中継する。APIキーや本文を nginx のアクセスログに出さない設定にした。
- `LLM_MIN_INTERVAL`、評価の `--limit` / JSON `question_count`、HTTP status を含む安全な LLM 接続エラー表示を追加した。
- `agent_format.py` に結果整形を分離し、記録名を `search` して `related` を返す trace フォールバック、一度だけの検索促しを追加した。canary 非混入テストも追加した。
- README、AGENTS.md、SECURITY、VERIFY、アーキテクチャ登録を更新した。

### 実行したコマンドと結果
- 変更前 `~/.local/bin/uv run pytest -q` → **99 passed, 144 subtests passed**。
- 変更後 `UV_CACHE_DIR=/tmp/labgraph-uv-cache ~/.local/bin/uv run pytest -q` → **106 passed, 144 subtests passed**。
- モック評価 → 再現率 **100%**、誤引用 **0**、記録なし **2/2**。
- GPU確認 → **8192 MiB total / 7655 MiB free**、計算プロセスなし。qwen2.5:7b を再利用し、実LLM評価 → 再現率 **62%**、誤引用 **1**、記録なし **2/2**、エラー **0**。
- OpenRouter中継確認 → キーなし POST は **401**、app から外部への直通は **blocked**。OpenRouter評価はキーを使わず未実行。
- 評価後に Ollama を停止し、app を `LLM_MODE=mock` に戻した。`trace-eval-latest.json` を回収した。

### 未解決・未検証
- OpenRouter の実モデル評価は利用者の API キーが必要なため未実行。qwen2.5:7b では Q5/Q8 の正解引用不足と Q7 の誤引用1件が残る。

## 2026-12-28 外部LLMオプトインとHELDOUT評価セット

### やったこと
- `LLM_MODE=openai` かつ `LLM_BASE_URL` のホストが `llm-egress` の場合を外部LLMとして一か所で判定し、
  `LABGRAPH_ALLOW_EXTERNAL_LLM=fictional-data-only` の無い起動・askを拒否した。restrictedとの組み合わせも拒否し、
  `/api/me` と画面バッジで外部送信中を表示するようにした。
- OpenRouterへ送る内容、app環境のAPIキー、無料モデルの保存・学習利用、実データ禁止をREADME/SECURITYに記載した。
- 既存10問の正解は変更せず、Q7/Q8のコードと文書の食い違いを調査した。直接回答の規則ではQ7=`tanaka:r5`、
  Q8=`suzuki:r2`が自然だが、コードの正解は維持した。`HELDOUT` 10問と `--set heldout` を追加した。
- `deploy/make_share_zip.sh` を追加し、gitで管理・未追跡かつ無視されていないファイルだけを共有zipに入れるようにした。

### 実行したコマンドと結果
- 開始時 `~/.local/bin/uv run pytest -q` → サンドボックスの127.0.0.1 bind拒否を除外して権限付き再実行、**106 passed, 144 subtests passed**。
- `tests/test_architecture.py` → **8 passed**。外部LLMテスト → **6 passed**。評価テスト → **5 passed**。
- 一時DBの標準mock評価 → 再現率 **100%**、記録なし **2/2**。HELDOUT mock評価 → 再現率 **62%**、記録なし **1/2**。
- `nvidia-smi --query-gpu=memory.free --format=csv` → NVIDIA driverに接続できず、qwen2.5:7bのHELDOUT評価は未実行。
- `LLM_API_KEY`、`LLM_MODEL`、外部オプトインはいずれも未設定。OpenRouter評価は未実行。
- `./deploy/make_share_zip.sh` → `../labgraph-share.zip` **0.2 MB**。100 MB超過警告なし。`.env`、モデル、data、trace出力は除外確認済み。

### 未解決・未検証
- qwen2.5:7bのHELDOUT実測、OpenRouter実モデル、ブラウザの外部バッジ、ネットワーク切断起動、実MCPクライアントは未検証。

## 2026-12-28 qwen2.5:7b standard / HELDOUT 実測

### やったこと
- 権限付きのサーバーシェルでは `nvidia-smi` が使用でき、空き **7655 MiB**、計算プロセスなしを確認した。
- `qwen2.5:7b`（4.7 GB）を確認し、HEAD `2a12bfa` のappを再ビルドしてstandard/heldoutをtrace評価した。
- 評価後にOllamaを停止し、appを `LLM_MODE=mock` で再起動した。GPUは **124 MiB used / 7655 MiB free** に戻った。

### 実行したコマンドと結果
- standard: 記録あり再現率 **62%**、誤引用 **1**、記録なし **2/2**、ツール呼び出し **9/10**、合計 **64.3秒**。
- heldout: 記録あり再現率 **75%**、誤引用 **2**、記録なし **2/2**、ツール呼び出し **8/10**、合計 **58.8秒**。
- HELDOUTの失敗はQ2がツール未呼び出しでJSON断片を回答、Q3がツール未呼び出しで存在しないIDを引用したもの。traceは `trace-eval-standard.json` と `trace-eval-heldout.json` に保存した。
- 復帰後のsmokeは、既存永続DBのパスワードが今回の一時環境変数と不一致でログイン系がNGになった。DB初期化は共有データを上書きするため実行していない。appの `LLM_MODE` は **mock**、GPUは解放済み。

### 未解決・未検証
- smoke全項目OKは未確認。永続DBの正しい初期パスワードを設定した環境で再実行が必要。OpenRouter、ブラウザの外部LLMバッジ、ネットワーク切断起動、実MCPクライアントは未検証。

## 2026-12-28 事前検索実験と追加評価セット

### やったこと
- standard2（同じ質問・直接回答規則の正解）と fresh（未使用記録中心の新10問）を、質問・正解・採用基準を先に固定してコミット `6d0805d` にした。
- `LABGRAPH_AGENT_PREFETCH=on` のときだけ、履歴のない質問の最初に `search_nodes` を擬似ツール呼び出しとして実行する機能を追加した。結果は通常の `run_tool` 経路で本文切り詰め・権限・related付与を通る。既定はoff。
- 評価JSONに事前実行の印を残し、ツール呼び出し質問数には事前実行だけを数えないようにした。
- `deploy/eval_gpu.sh` を追加し、GPU空き容量・計算プロセスの事前確認、4セット×2条件、失敗時もOllama停止・モック復帰・smoke実行するcleanupを実装した。

### 実行したコマンドと結果
- `sh -n deploy/eval_gpu.sh`、静的テスト → **9 passed**（architecture 8 + スクリプト1）。
- 一時DBの事前実行offモック評価: standard **100% / 2/2**、standard2 **88% / 2/2**、heldout **62% / 1/2**、fresh **50% / 1/2**。モック値は性能値ではない。
- GPU実評価スクリプトは未実行。利用者のシェルで `cd ~/researchsystem-v1 && sh deploy/eval_gpu.sh` を実行する。

### 未解決・未検証
- FRESHの事前実行オン/オフによる実LLM比較と採用判断、GPU上の実行、appのsmoke、ブラウザ、ネットワーク切断起動、実MCPクライアント、クラウドモデルは未検証。

## 2026-12-28 事前実行比較の開始確認と既知の弱点

### やったこと
- `PROMPT_QWEN.md` の未コミット差分だけをコミット `8c2a181` にした。
- 作業ツリーと直近のコミットを確認し、リポジトリ直下の `trace-eval-off-*.json` / `trace-eval-on-*.json` は0個だった。
- 指定された既知の弱点を `docs/EVALUATION.md` と `docs/DECISIONS.md` に実測前の固定記録として追記した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **120 passed, 144 subtests passed in 141.70s**。

### 未解決・未検証
- `deploy/eval_gpu.sh` の修正、GPU上の実LLM比較、appのsmoke、ブラウザ、ネットワーク切断起動、実MCPクライアント、クラウドモデルは未検証。

## 2026-12-28 eval_gpu.sh の回復処理

### やったこと
- `deploy/eval_gpu.sh` を修正し、評価1問の失敗を記録して残りの条件・セットへ進み、最後に非0終了するようにした。
- Ollamaの応答とモデル有無を分けて最大60秒待ち、appはコンテナ内の `127.0.0.1:8000` に最大60秒HTTP確認してから評価・smokeを実行するようにした。
- 起動前に `jq` と作業ツリーを確認し、既存の結果ファイルを `trace-eval-old-*` へ退避するようにした。要約に `summary.errors` を追加し、結果が無い条件を失敗表示にした。
- `tests/test_eval_gpu_script.py` に、一時ディレクトリと偽の `docker` / `nvidia-smi` / `jq` / `git` を使う実行テストを追加した。

### 実行したコマンドと結果
- `sh -n deploy/eval_gpu.sh` → 成功。
- `~/.local/bin/uv run pytest -q tests/test_eval_gpu_script.py` → **5 passed**。
- `~/.local/bin/uv run pytest -q` → **124 passed, 144 subtests passed in 138.15s**。

### 未解決・未検証
- GPU上の8条件×セットの実LLM評価、appのsmoke、ブラウザ、ネットワーク切断起動、実MCPクライアント、クラウドモデルは未検証。評価JSONはまだ無い。

## 2026-12-28 事前実行オン/オフ実測の検証

### やったこと
- `trace-eval-{off,on}-{standard,standard2,heldout,fresh}.json` の8ファイルを読み取り、コミット・セット・モデル・エラー・質問数・`prefetch` を検証した。全8ファイルが有効だった。
- freshの固定基準で採用判定し、事前実行は不採用、既定オフを維持すると文書化した。
- 失敗の分類、記録なしNGの分類、次の実験の案を `docs/EVALUATION.md` に追記した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **124 passed, 144 subtests passed in 144.96s**。
- 指定の `~/.local/bin/uv run python - <<'EOF' ... EOF` → 8ファイルすべて **有効**。fresh採用判定は **満たさない**。
- `docker compose exec -T app python deploy/smoke.py` → Docker API権限不足で実行できず。

### 未解決・未検証
- `smoke.py`、ブラウザ、ネットワークを切った起動、実MCPクライアント、クラウドモデルは未検証。次の実験の質問・正解・実装は未着手で、承認待ち。

## 2026-12-28 FRESH2 引用指示実験の準備

### やったこと
- PROMPT_QWEN.md の更新を `c552690` にコミットした。
- standard の失敗を standard2 の正解で見直した。Q3/Q7 は正解が1.00になり、Q5/Q8は0.00のまま。4問とも回答は2回で同じだった。
- FRESH2(記録あり16問・記録なし4問)、引用指示、採用基準を実装前に `5bb5756` としてコミットした。
- `LABGRAPH_AGENT_CITE_HINT=on` のときだけ固定引用指示を追加する `system_prompt()` と `agent_options()` を実装した。評価JSONに `agent_options` を追加し、Composeと `.env.example` に設定を追加した。既定値はオフ。
- `deploy/eval_gpu.sh --compare cite` と `fresh2` を追加した。cite条件は事前実行オフで固定し、結果ファイル名を `trace-eval-cite-<条件>-<セット>.json` とした。既存結果は移動・上書きせず、smoke出力を `data/smoke-last.txt` に保存・表示する。
- `tests/test_eval_gpu_script.py` にciteの環境変数・ファイル名・既存結果保護・smoke保存の実行テストを追加した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q`(作業0) → **124 passed, 144 subtests passed in 142.44s**。
- standard2見直しスクリプト → Q3/Q7は1.00、Q5/Q8は0.00、全問で回答一致。
- `sh -n deploy/eval_gpu.sh` → 成功。
- `~/.local/bin/uv run pytest -q tests/test_agent.py tests/test_evaluate.py tests/test_compose.py tests/test_architecture.py` → **47 passed**。
- `~/.local/bin/uv run pytest -q tests/test_eval_gpu_script.py` → **7 passed**。
- `~/.local/bin/uv run pytest -q`(最終) → **130 passed, 144 subtests passed in 144.97s**。

### 未解決・未検証
- 実LLMのFRESH2 citeオン/オフ比較、`smoke.py`、ブラウザ、ネットワークを切った起動、実MCPクライアント、クラウドモデルは未検証。次は利用者のGPUシェルで評価を実行する。

## 2026-12-28 FRESH2 引用指示実測

### やったこと
- `trace-eval-cite-off-fresh2.json` と `trace-eval-cite-on-fresh2.json` を指定スクリプトで検証した。結果は有効だった。
- 再現率、誤引用、記録なし、自力tool、失敗分類、改善/悪化した質問、記録なしNGを `docs/EVALUATION.md` に記録した。
- 採用基準を満たさなかったため、引用指示は不採用、既定オフを維持する。

### 実行したコマンドと結果
- 作業5の指定 `~/.local/bin/uv run python - <<'EOF' ... EOF` → **検証: 有効**、判定 **満たさない**。
- `data/smoke-last.txt` → 静的ファイル・未ログインAPI・誤パスワードはOK、3利用者ログイン以降の5項目はNG。

### 未解決・未検証
- smokeのNG原因確認、ブラウザ、ネットワークを切った起動、実MCPクライアント、クラウドモデルは未検証。既定値の変更は行わない。

## 2026-12-28 Phase 7 作業1: smoke原因調査

### やったこと
- `deploy/smoke.py`、`deploy/entrypoint.sh`、`docker-compose.yml`、`features/web_startup.py` を確認した。
- `smoke.py` は3人分の `LABGRAPH_INITIAL_PASSWORD_*` を環境変数または `.env` から読み、DBの認証ハッシュと照合する。`entrypoint.sh` は既存DBを作り直さず、起動時に `web_startup.check_startup()` が3人分のパスワード設定を確認する。
- 一時DB・一時サーバーを作り、テスト用パスワードで smoke を実行した。既存DBや共有ボリュームは使用していない。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **130 passed, 144 subtests passed in 146.25s**。
- 一時DBで `labgraph.py seed --reset`、`labgraph.py serve`、`deploy/smoke.py` → **8項目すべてOK**。

### 未解決・未検証
- 実機のNG原因は、永続ボリュームのDBが保持するハッシュと現在の環境変数のパスワードが違うという仮説。実機のDBでは未確認で、作業2完了後に利用者が `user-password` で直す。

## 2026-12-28 Phase 7 作業2〜5: マルチユーザー対応

### やったこと
- 作業2: `lib/admin.py` に管理者権限、利用者追加・再設定・無効化、プロジェクトと所属の管理、一覧を実装した。`features/admin.py` と `labgraph.py` の専用CLIから呼び出し、パスワードは引数・JSONに入れずTTYの非表示入力または非TTYの標準入力1行で受け取る。`COMMANDS` には管理コマンドを追加していない。
- 作業3: Web起動時の確認を「既存DBに利用者が1人以上いること」に変更した。固定3利用者の初期パスワード変数はseed専用のままにした。
- 作業4: ログイン中の本人だけが現在のパスワードを確認してWebで変更できるようにした。変更後は他セッションとその会話履歴を破棄し、本人のセッションを維持する。画面のパスワード入力は `type=password` にした。
- 作業5: B1〜B6を実サーバーで検証する `tests/test_multiuser.py`、READMEの管理者・利用者・SSHトンネル手順、SECURITYと判断記録を追加した。管理者フラグは記録閲覧権限を広げず、Web・AI・MCPに管理ルートを公開していない。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_multiuser.py` → **6 passed** (B1〜B6、実HTTPサーバー)。
- `sh -n deploy/entrypoint.sh deploy/eval_gpu.sh` → 成功。
- `~/.local/bin/uv run pytest -q` → **136 passed, 144 subtests passed in 155.65s**。
- 一時DBのモック評価 → 記録あり8問の平均再現率 **0.875**、誤引用 **0**、記録なし正解 **2/2**、エラー **0**。agent/evaluate本体は変更していないため、作業前のモック評価値を維持した。
- `git diff --check` → 成功。
- 作業2のコミット: `8acc3e0`、作業3: `0a8dbb8`、作業4: `29266ba`。作業5の文書・統合試験はこのコミット。

### 未解決・未検証
- 実機の永続DBでのsmoke NG原因の確認と、実LLM、Dockerコンテナ、実ブラウザのパスワード変更は未検証。利用者が再ビルド後に管理者CLIで既存利用者のパスワードを再設定してsmokeを再実行する必要がある。

## 2026-12-29 Phase 8 作業0〜1: 分野共通の型とエッジ

### やったこと
- `explain_plan.md` を確認し、PROMPT_QWEN.md とともに Phase 8 の計画文書としてコミットした。
- 作業0で一時DBを5回ずつseedし、モック評価を実行した。Q8の揺れを修正せず、原因だけを調査した。
- 作業1で `question` / `source` / `artifact` 型を追加した。`answers` / `depends_on` を追加し、`supports` / `refutes` / `based_on` / `cites` の許容先を拡張した。
- `type_labels` を `schema.yaml` に追加し、`/api/schema` から返すようにした。画面の型名表示は固定表を削除し、設定の `type_labels` を使い、未設定時は型名にフォールバックする。

### 実行したコマンドと結果
- `git status --short && git log --oneline -3 && ~/.local/bin/uv run pytest -q` → **136 passed、144 subtests passed in 158.71s**。
- 一時DBで `seed --reset` + `eval --trace` を5回実行 → 再現率 **1.000 / 0.875 / 0.875 / 1.000 / 1.000**。Q8の正解引用は **5回中3回取得、2回不足**。
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_search_trace.py tests/test_web.py` → **32 passed in 17.53s**。

### 未解決・未検証
- モックQ8は、検索結果の同率時のID順がseedごとのランダムIDで変わり、固定MockLLMが先頭の実験/決定を選ぶため結果が揺れると判断した。今回は仕様どおり修正しない。
- 3分野のデータ、追加ワークフロー、C1〜C3の受入テストは未着手。

## 2026-12-29 Phase 8 作業2: 3分野の架空データ

### やったこと
- `seed-domains --user <管理者> [--db パス]` を追加した。管理者CLIの経路で4利用者(`aoki`、`ito`、`ueno`、`mori`)と3プロジェクトを作り、moriを数学・歴史の両方に所属させる。
- 新規利用者のパスワードはランダムハッシュだけをDBに保存し、出力しない。既存利用者のパスワードと管理者フラグは変更しない。
- `seed_domains/` にゲーム開発11件、数学11件、歴史12件の架空Markdownを追加した。各分野に問いから決定・根拠へつながる来歴とCANARYを含めた。
- 同じコマンドを再実行してもノード・エッジを重複させないよう、既存のMarkdown取り込みの冪等性を利用した。

### 実行したコマンドと結果
- 一時DBで `seed --reset` → `admin-bootstrap` → `seed-domains` → **users_created=4、projects_created=3、created=34、links=36**。
- 同じ一時DBで `seed-domains` を再実行 → **users_created=0、projects_created=0、created=0、unchanged=34、links=36**。
- SQLite確認 → **nodes=64、edges=78** (標準seed 30/42 + 分野データ34/36)。
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_search_trace.py` → **19 passed in 7.13s**。

### 未解決・未検証
- 追加ワークフローとC1〜C3の受入テストは未着手。新規利用者のログインは管理者が `user-password` で設定してから確認する。

## 2026-12-29 Phase 8 作業3: 分野非依存ワークフロー

### やったこと
- `config/workflows/next_step.yaml` を追加した。実験に限定せず、問い・仮説・資料・結果・議論・決定を確認して次の取り組みを提案する内容にした。
- 既存の `explain_decision.yaml` と `plan_next_experiment.yaml` は変更していない。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_search_trace.py` → **19 passed in 7.13s** (作業2時点)。
- `load_workflows()` の追加YAML読み込みを、後続の全テストで確認する。

### 未解決・未検証
- C1〜C3の受入テストと、3分野のWeb・AI表示は未着手。

## 2026-12-29 Phase 8 作業4: C1〜C3受入テストと文書

### やったこと
- `tests/test_domains.py` にC1〜C3を追加した。3分野のwhy来歴、設定コピーによる型・エッジ・ワークフロー追加、所属外記録の検索・取得・来歴・近傍・偽LLM・提案承認の遮断を確認する。
- READMEに `seed-domains`、4利用者のパスワード設定、分野別ログイン確認の手順を追加した。
- `explain_plan.md` のC状態を、全テスト通過後に「達成(テスト上)」へ更新した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_domains.py` → **3 passed in 9.60s**。
- `~/.local/bin/uv run pytest -q` → **139 passed、144 subtests passed in 169.33s**。
- `git diff --check` → 成功。

### 未解決・未検証
- 実LLMを使った分野横断評価、実ブラウザでの3分野確認、実機Docker smoke、バックアップは未検証。Cの受入テストは架空データ・モックLLM・一時DBでの結果。

## 2026-12-29 Phase 9 作業0〜1: 同順位・LLM間隔・egress設定

### やったこと
- 作業0でPROMPT_QWEN.mdを `ac27e1d` にコミットし、開始時の全テストを確認した。
- 検索の一致語数・bm25の順位付けは維持したまま、同順位の最終キーをnodesの挿入順(rowid)にした。来歴の同時刻エッジもedgesのrowid順にした。
- `OpenAILLM` の `LLM_MIN_INTERVAL` の最終呼び出し時刻をモジュール共有にし、質問ごとにインスタンスを作り直しても間隔を守るテストを追加した。
- OpenRouter中継に `proxy_read_timeout 130s` を追加し、READMEの分野データ手順に初回の `admin-bootstrap` を追加した。

### 実行したコマンドと結果
- 作業0 `~/.local/bin/uv run pytest -q` → **139 passed、144 subtests passed in 161.76s**。
- 作業1 `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_search_trace.py tests/test_openrouter.py` → **24 passed in 8.07s**。
- 修正後、一時DBで `seed --reset` + `eval --trace` を5回実行 → 再現率 **0.875 / 0.875 / 0.875 / 0.875 / 0.875**。Q8は5回とも同じ順序で正解IDが不足した。値を1.000にする調整はしていない。
- `~/.local/bin/uv run pytest -q` → **141 passed、144 subtests passed in 164.53s**。

### 未解決・未検証
- Q8は安定したが、固定MockLLMが質問に対して正解記録を選ばないため不足が残る。今回は評価値の調整を行わない。
- 実LLMの分野横断評価、実機のegress経路、Docker smoke、ブラウザ確認は未検証。

## 2026-12-29 Phase 9 作業2: 共同タスク

### やったこと
- `task` ノード型と `addresses` エッジを追加し、担当者・期限・状態(todo/doing/done)を検証するようにした。
- タスクの担当者はWebで閲覧可能な利用者に限定し、作成・編集・提案作成・提案承認の全経路で検証するようにした。
- 担当者またはownerだけがCLI/Webで状態だけを変更でき、AI/MCP経路は拒否する。version競合、改訂履歴、監査ログも既存経路で処理する。
- `tasks` 一覧コマンドとWeb API・画面を追加した。状態絞り込み、期限順、タスク作成、状態変更に対応した。
- 共同タスクの権限・提案・競合・Web APIを `tests/test_tasks.py` と `tests/test_web.py` に追加した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_tasks.py tests/test_web.py` → **26 passed in 14.82s**。
- `git diff --check` → 成功。

### 未解決・未検証
- 作業3以降の議論ノード、origin表示、分野評価、バックアップ/復元、最終統合試験は未着手。

## 2026-12-29 Phase 9 作業3: 他人の記録への議論

### やったこと
- `discuss(target,title,body)` と `discussions(target)` を追加し、議論ノードと `discusses` エッジを同一トランザクションで作成・一覧化するようにした。
- 対象が見えない場合は対象不存在と同じ404にし、議論の公開範囲・機密度は対象より広くできないようサーバーで検証する。任意の狭い指定は許可する。
- 記録詳細に議論一覧と追加欄を追加し、APIも `GET/POST /api/nodes/{id}/discussions` として提供した。
- 権限、不可視対象、公開範囲の制限、Web APIを `tests/test_discussions.py` と `tests/test_web.py` に追加した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_discussions.py tests/test_tasks.py tests/test_web.py` → **30 passed in 18.37s**。
- `git diff --check` → 成功。

### 未解決・未検証
- 作業4以降のorigin表示、分野評価、バックアップ/復元、最終統合試験は未着手。

## 2026-12-29 Phase 9 作業4: 記録のorigin

### やったこと
- `node_revisions` の版1 `reason` が `proposal ` で始まるかから、`human` / `ai` の `origin` をサーバーで導出するようにした。
- originはattrsや改訂スナップショットへ保存せず、後続編集でも版1の判定を維持する。取得・検索・来歴と画面に表示する。
- 作成時のreasonをWeb/APIや提案payloadから指定できないこと、AI提案由来のoriginが編集後も変わらないことをテストした。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_origin.py` → **11 passed in 3.22s**。
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_origin.py tests/test_search_trace.py tests/test_import_proposals.py tests/test_web.py` → **52 passed中51 passed**。初回はテストの根拠ノードにエッジがなく失敗したため、テストを修正し、上記の再実行で **11 passed** を確認した。
- `git diff --check` → 成功。

### 未解決・未検証
- 作業5以降の分野評価、バックアップ/復元、最終統合試験は未着手。

## 2026-12-29 Phase 9 作業5: 分野横断評価の質問固定

### やったこと
- `features/eval_domain_questions.py` にゲーム開発・数学研究・歴史ゼミの12問ずつを追加した。各分野は記録あり8問・記録なし4問で、質問者と正解import_keyを固定した。
- `docs/EVALUATION.md` に36問の質問、正解、質問者を一覧化した。質問文にseedの題名をそのまま使っていない。
- テストで正解キーの存在と、指定利用者のagent経路での可視性を確認した。LLM・モックの評価実行はしていない。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_domains.py` → **12 passed in 12.73s**。
- 上記テストではLLM・モック評価を起動していない。

### 未解決・未検証
- 作業6以降のバックアップ/復元、最終統合試験は未着手。

## 2026-12-29 Phase 9 作業6: バックアップと復元

### やったこと
- `labgraph.py backup --user <管理者> --out <ファイル>` を追加した。SQLiteのオンラインバックアップAPIで整合したコピーを作り、出力先を0600にし、コピー内のsessionsを削除する。
- `labgraph.py restore --from <ファイル> --db <新しいパス>` を追加した。復元元・復元先の整合性を検査し、既存の復元先は上書きしない。復元先も0600にする。
- バックアップは管理者だけが実行でき、Web・AI・MCPには経路を追加していない。失敗時は新規作成したファイルを残さない。
- テーブル一致、セッション削除、権限、既存ファイル保護、不正SQLite拒否をテストした。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_backup.py` → **11 passed in 2.68s**。
- `git diff --check` → 成功。

### 未解決・未検証
- 作業7の最終統合テスト、HANDBOOK、READMEと計画文書の状態更新は未着手。

## 2026-12-29 Phase 9 作業7: 受け入れテストと手順書

### やったこと
- `tests/test_collaboration.py` にD1〜D4とF1の受け入れ確認を追加した。タスク一覧、議論一覧、originを含む結果で、権限外のCANARYが出ないことも確認する。
- `docs/HANDBOOK.md` に、利用者追加・ログイン・記録・タスク・議論・質問・バックアップ/復元のDocker Compose手順を追加した。実行していないDocker操作は未検証と明記した。
- READMEにバックアップ/復元の管理者CLIを追加し、`explain_plan.md` のDを達成(テスト上)、E/Fを未のまま更新した。

### 実行したコマンドと結果
- `docker --version` → **Docker version 29.3.0**。共有環境を変更するCompose起動は実行していない。
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_collaboration.py` → **12 passed in 3.84s**。
- `~/.local/bin/uv run pytest -q` → **161 passed, 144 subtests passed in 185.60s**。
- `git diff --check` → 成功。

### 未解決・未検証
- E1の実LLMによる分野別評価は未実行。固定質問の正解・可視性だけを確認した。
- F2の実機Docker smoke、F3の開発者以外による手順書実行、実ブラウザでの最終確認は未検証。
- 直近のモック評価5回は作業1時点の **0.875 / 0.875 / 0.875 / 0.875 / 0.875** で、今回再実行していない。

## 2026-12-29 Phase 9 議論機密度の補正

### やったこと
- 議論の機密度判定を補正し、対象より緩い値(public/internal)を拒否し、対象以上に厳しい値(restricted)だけを許可するようにした。
- 既存の議論テストを新仕様に合わせ、agent経路ではrestricted議論が見えないことを確認するテストを追加した。
- HANDBOOKの`.env`作成を既存ファイルを上書きしない形にした。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_discussions.py tests/test_discussion_permissions.py` → **13 passed in 4.52s**。
- `~/.local/bin/uv run pytest -q` → **163 passed, 144 subtests passed in 195.36s**。

## 2026-12-29 次段階 作業0: 開始時の確認

### やったこと
- 更新された `PROMPT_QWEN.md` を `fb78d2c` にコミットした。AGENTS.md は変更していない。
- コミット前の `git status --short` は空で、直近ログは `fb78d2c`、`b3fd8c1`、`fe8a6ec` だった。

### 実行したコマンドと結果
- `git status --short && git log --oneline -3` → statusは空、上記3コミットを確認。
- `~/.local/bin/uv run pytest -q` → **163 passed, 144 subtests passed in 194.68s**。

### 未解決・未検証
- 作業1以降の権限総当たり、ファイル分割、分野評価実行、Docker確認、実LLM評価は未着手。

## 2026-12-29 次段階 作業1: 権限の総当たり確認

### やったこと
- `tests/test_permission_matrix_collab.py` を追加し、`web/cli/agent/mcp` × `private/project/lab` × `public/internal/restricted` × owner/担当者/同じプロジェクト/所属外の組み合わせを確認した。
- `get_node`、検索、来歴、近傍で見えない記録の本文・題名・IDが出ないこと、originを含む結果でも同じことを確認した。
- タスクの担当者・owner権限、AI/MCP状態変更拒否、議論の対象範囲継承、提案の権限継承、承認者制限を確認した。
- 親記録の公開範囲を狭めた場合の議論とタスクの現状結果を確認した。仕様は変更していない。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_permission_matrix_collab.py` → **12 passed, 216 subtests passed in 60.80s**。
- `~/.local/bin/uv run pytest -q` → **167 passed, 360 subtests passed in 247.06s**。
- `git diff --check` → 成功。

### 未解決・未検証
- 親を狭めた後も既存の議論ノードが作成時のlab可視性で取得できる挙動は、仕様判断待ち。タスクの狭小化は担当者検証により拒否される。
- 作業2以降のファイル分割、分野評価実行、Docker確認、実LLM評価は未着手。

## 2026-12-29 次段階 作業2: 上限に近いファイルの分割

### やったこと
- `features/agent.py` からセッション状態と結果整形を `features/agent_state.py` に分離した。
- `features/evaluate.py` から使用量ラッパーを `features/eval_helpers.py`、採点と集計を `features/eval_scoring.py` に分離した。
- `features/web.py` からセッション確認と認証APIを `features/web_session.py` に分離した。
- 新しいモジュールを `tests/test_architecture.py` の既存の層に登録し、動作は変更しないようにした。
- 分割後に判明した `web_session.py` の接続関数参照を修正した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_web.py tests/test_smoke.py` → **25 passed in 15.08s**。
- 架空シードの一時DBで `LLM_MODE=mock ~/.local/bin/uv run python labgraph.py eval --user suzuki --db <一時DB>` → 記録あり8問の再現率 **0.875**、誤引用 **0**、記録なし **2/2**。
- `~/.local/bin/uv run pytest -q` → **167 passed, 360 subtests passed in 264.04s**。
- `git diff --check` → 成功。

### 未解決・未検証
- 作業3の分野横断評価コマンド、作業4以降のDocker確認と実LLM評価は未着手。

## 2026-12-29 次段階 作業3: 分野横断評価の実行機能

### やったこと
- `labgraph.py eval --set domain` を追加した。質問に設定された `user` を使い、全問を `explain_decision` で実行する。
- 分野ごとに再現率、誤引用数、記録なしの成功数、E1判定を表示し、結果JSONの `domains` に保存する。
- `--set domain --user ...` を理由付きで拒否し、分野データが無い場合は `seed-domains` を案内して停止する。
- 偽LLMを使うテストで、質問者の切り替え、E1集計、JSON保存、拒否・データ不足を確認した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_domains.py` → **14 passed in 21.88s**。
- 一時DBで `seed` → `admin-bootstrap` → `seed-domains` → `LLM_MODE=mock ~/.local/bin/uv run python labgraph.py eval --set domain ...` を全36問で実行し、最後まで完走してJSONを保存した。
- 上記モック実行の分野別結果: game **再現率75%、誤引用0、記録なし3/4、E1合格**、math **50%、0、0/4、E1不合格**、history **50%、0、0/4、E1不合格**。
- `LLM_MODE=mock ~/.local/bin/uv run python labgraph.py eval --set domain --user suzuki ...` → `--set domain では --user を指定できません`、終了コード1。
- `~/.local/bin/uv run pytest -q` → **169 passed, 360 subtests passed in 270.28s**。
- `git diff --check` → 成功。

### 未解決・未検証
- モック実行のE1不合格は記録したが、実LLMの分野横断評価は未実行。作業4以降のDocker確認も未着手。

## 2026-12-29 次段階 作業4: Docker実機確認

### やったこと
- Composeのproxy公開ポートを `LABGRAPH_PROXY_PORT` で変更できるようにし、smokeとegress確認も同じ環境変数を使うようにした。
- `labgraph-verify` だけを使ってイメージを再ビルドし、ポート18080でapp/proxyを起動した。
- seed済みDBへ管理者ブートストラップと分野データ投入を行い、HTTPでログイン、タスク作成、状態変更、議論追加、提案作成・承認を確認した。
- 管理者CLIのバックアップを `docker compose cp` でホストへ取り出し、`labgraph-verify-restore` の新規DBへ復元してE2、タスク、承認済み提案を確認した。
- 確認後、両検証プロジェクトを `down -v` で片付けた。実ブラウザは使っていない。

### 実行したコマンドと結果
- `docker compose config --quiet` → 成功。
- `docker compose build` → 成功。`labgraph-app:poc` を再ビルドした。
- `~/.local/bin/uv run python deploy/smoke.py --url http://127.0.0.1:18080` → **全8項目 OK**。
- `LABGRAPH_PROXY_PORT=18080 sh deploy/check_egress.sh` → 外部接続失敗 **OK**、UI **200**、終了コード0。
- `docker compose -p labgraph-verify ... backup`、`docker compose cp`、`labgraph-verify-restore ... restore` → **成功**。
- `~/.local/bin/uv run pytest -q` → **169 passed, 360 subtests passed in 258.02s**。
- `git diff --check` → 成功。

### 未解決・未検証
- `deploy/check_egress.sh` の直接実行は実行権限不足で失敗したため、`sh deploy/check_egress.sh` で確認した。
- 実ブラウザ、開発者以外によるハンドブック実行、GPU/vLLM、実LLM評価は未検証。

## 2026-12-29 次段階 作業A: 未コミット変更の引き継ぎ

### やったこと
- `git diff` を確認し、`PROMPT_QWEN.md` の作業A〜Lへの更新と、作業B向けのDocker公開ポート・smoke・egress・検証文書の変更を保持した。
- 既存のDocker検証記録と変更内容が対応していることを確認した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **169 passed, 360 subtests passed in 268.80s**。

### 未解決・未検証
- 作業Bの実Docker確認、作業C以降は未着手。

## 2026-12-29 次段階 作業B: Docker実機確認

### やったこと
- `labgraph-verify` だけを対象にイメージを再ビルドし、ポート18080でapp/proxyを起動した。
- smoke、egress、管理者初期化、分野データ投入、HTTPでのタスク・議論・提案承認を確認した。
- バックアップを `docker compose cp` でホストの一時領域へ取り出し、`labgraph-verify-restore` の新規DBへ復元した。
- `docker compose cp` 後のUID不一致（1000:1000、0600）を発見した。対象バックアップだけをapp UID(10001)に変更後、復元内容を確認した。
- 2つの検証プロジェクトを `down -v --remove-orphans` で片付けた。既存の別プロジェクトは操作していない。

### 実行したコマンドと結果
- `docker compose -p labgraph-verify build` → 成功。`labgraph-app:poc` を再ビルドした。
- `~/.local/bin/uv run python deploy/smoke.py --url http://127.0.0.1:18080` → **8項目すべてOK**。
- `LABGRAPH_PROXY_PORT=18080 sh deploy/check_egress.sh` → **外部接続失敗OK、UI 200 OK**。
- HTTP確認 → **ログイン、タスク、状態変更、議論、提案承認すべて成功**。
- backup / `docker compose cp` / restore → **UID修正後に成功**。復元DBのタスク、議論、承認済み提案を確認。
- `docker compose -p labgraph-verify down -v --remove-orphans` と restore版 → **成功**。

### 未解決・未検証
- `docker compose cp` は非root実行時の所有者を引き継がず、復元前に所有者修正が必要だった。手順書への反映は作業Cで行う。
- 実ブラウザ、GPU/vLLM、開発者以外によるハンドブック実行は未検証。

## 2026-12-29 次段階 作業C: ハンドブック実行

### やったこと
- ハンドブックをDockerの隔離プロジェクトで上から実行し、起動、管理者化、利用者追加、分野投入、パスワード設定、バックアップ、外部取り出し、復元DB切り替えを確認した。
- 非TTYの管理CLIはパスワードを標準入力1行で受けるため、`read -r -s` と `printf` を使う手順へ修正した。
- `docker compose cp` 後の所有者修正、復元DBを `labgraph.db` へ切り替えて再起動する手順を追加した。
- 各項目に確認状況を記載し、実ブラウザと開発者以外の確認は未検証とした。

### 実行したコマンドと結果
- ハンドブック相当のDocker手順 → **完走**。非TTY入力、バックアップ外部取り出し、復元DB切り替えを確認。
- `~/.local/bin/uv run pytest -q` → **169 passed, 360 subtests passed in 260.64s**。
- `git diff --check` → 成功。

### 未解決・未検証
- 実ブラウザ、開発者以外による手順実行、GPU/vLLM、実LLM評価は未検証。

## 2026-12-29 次段階 作業D: 同時実行の確認

### やったこと
- `tests/test_parallel_operations.py` を追加し、独立SQLite接続の5ワーカーでタスク状態変更、議論2件、提案承認、バックアップを同時実行した。
- 同じ提案を2並行で承認し、勝者1件、敗者は「この提案は決定済みです」、作成ノード1件を確認した。
- バックアップのSQLite整合性とセッション削除を確認した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_parallel_operations.py` → **2 passed in 2.64s**。
- `~/.local/bin/uv run pytest -q` → **171 passed, 360 subtests passed in 265.45s**。
- `git diff --check` → 成功。

### 未解決・未検証
- このテストは同一ホストのSQLite並行処理を確認したもので、複数ホスト・ネットワークファイルシステムは対象外。

## 2026-12-29 次段階 作業E: 異常な入力の確認

### やったこと
- CLIの全 `COMMANDS` に不正JSONを渡し、欠けた必須引数、型違い、不正日付、長い文字列を確認するテストを追加した。
- Web APIの不正JSON、必須項目欠落、型違い、不正日付、空・長い入力を確認するテストを追加した。
- CLIのJSON変換・フラグ型変換を400系の日本語エラーにし、想定外の500にならないよう修正した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_invalid_inputs.py` → **5 passed, 55 subtests passed**。
- `~/.local/bin/uv run pytest -q` → **176 passed, 415 subtests passed in 263.06s**。
- `git diff --check` → 成功。

### 未解決・未検証
- 長い文字列の上限を新たに設ける仕様はなく、500にならないことだけを確認した。

## 2026-12-29 次段階 作業F/G: 実LLM評価と失敗分類

### やったこと
- コミット `94e3e13`、Ollama `qwen2.5:7b`、同一の分野DBで `eval --set domain --trace` を2回実行した。
- game / math / history の再現率、誤引用、記録なし成功、E1判定を `docs/EVALUATION.md` に記録した。
- 失敗質問を「検索で届かない」「届いたが引用しない」「誤引用」「記録なしの失敗」に分類し、改善案を3件以内で記録した。
- 評価JSONを `/tmp/labgraph-domain-results/` へ取り出し、評価後にOllamaと検証プロジェクトを停止・削除した。

### 実行したコマンドと結果
- GPU確認 → RTX 2070 / 空き7655 MiB / 計算プロセスなし。
- `ollama list` → `qwen2.5:7b` 4.7 GB を確認。
- `eval --set domain --trace` 2回 → **両回とも全36問を完走**。E1は1回目game/mathのみ合格、2回目mathのみ合格。
- `~/.local/bin/uv run pytest -q` → **176 passed, 415 subtests passed in 278.29s**。

### 未解決・未検証
- E1は2回とも全分野合格ではないため未達成。改善は行っていない。
- 評価結果は架空データ・qwen2.5:7b・固定質問に限られ、一般性能を示さない。

## 2026-12-29 次段階 作業H: 監査ログの確認

### やったこと
- 全データ操作と管理CLIの監査アクションを確認するテストを追加した。
- `visible`、`projects`、`proposals`、重複エッジ、Markdown取り込みの監査漏れを追加した。
- 本文、パスワード、`token_hash` が監査ログに残らないことを確認し、対応表をSECURITY.mdに記録した。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_audit_coverage.py` → **1 passed in 4.89s**。
- `~/.local/bin/uv run pytest -q` → **177 passed, 415 subtests passed in 278.19s**。
- `git diff --check` → 成功。

### 未解決・未検証
- 監査ログ自体の改ざん防止はPoCの対象外。

## 2026-12-29 次段階 作業I: 画面の安全確認と整理

### やったこと
- 静的JavaScript/HTMLに `innerHTML`、`insertAdjacentHTML`、`eval`、`Function`、`outerHTML` がないことをテストした。
- 静的ファイル全ての配信、タスク・議論APIの未ログイン、Content-Type、権限外拒否を確認するテストを追加した。
- 399行だった `app.js` を検索、記録詳細、タスク、パスワード、来歴の画面別ファイルへ分割し、最大170行にした。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_static_security.py` → **3 passed, 21 subtests passed**。
- `~/.local/bin/uv run pytest -q` → **180 passed, 436 subtests passed in 275.07s**。
- `git diff --check` → 成功。

### 未解決・未検証
- 実ブラウザでの最終操作は未検証。静的配信とAPI境界はTestClientで確認した。

## 2026-12-29 次段階 作業J: テスト速度の測定

### やったこと
- `pytest --durations=20` で遅いテストを測定した。
- 最遅は権限マトリクスの65.91秒、次いでオフライン梱包21.32秒、CANARY権限13.78秒、モック評価12.56秒だった。
- 権限マトリクスは経路×公開範囲×機密度×利用者の全組み合わせ、評価・梱包はサブプロセスや配布内容を確認しているため、同じ確認内容を減らさず安全に短縮できる変更は今回は入れなかった。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q --durations=20` → **180 passed, 436 subtests passed in 274.54s**。

### 未解決・未検証
- テスト実行時間は約4分35秒のまま。並列実行や依存追加による短縮は行っていない。

## 2026-12-29 次段階 作業K: P1/P2設計メモ

### やったこと
- `docs/DESIGN_P1_P2.md` を追加し、P1(接続、認証制限、CSRF、権限試験、監査)とP2(バックアップ、移行、削除・持ち出し・退会)について、現状、2案以上、判断材料、利用者の決定事項を記載した。
- 公開範囲を後から狭めた記録について、議論とタスクを親に従属させる案と作成時範囲を維持する案を記載した。

### 実行したコマンドと結果
- `wc -l docs/DESIGN_P1_P2.md` → **103行**。
- `~/.local/bin/uv run pytest -q` → **180 passed, 436 subtests passed in 275.54s**。
- `git diff --check` → 成功。

### 未解決・未検証
- P1/P2の案は未決定。TLS、実ブラウザ、開発者以外の権限試験、自動バックアップ訓練は未確認。

## 2026-12-29 次段階 作業L: 現状文書と引き継ぎの更新

### やったこと
- `explain_plan.md` の現状、PoCの合否、Phase 10/11の状態を実測結果に更新した。
- `README.md` にテスト件数、Docker確認、実LLM評価の合否、未確認項目を追記した。
- E1は2回とも全分野合格ではないため未達成、FはF1/F2のみ確認済みでF3未確認と記録した。
- P1/P2は設計メモまでで、実装・最終決定を行っていない。

### 作業A〜Kの結果

| 作業 | 状態 | コミット |
|---|---|---|
| A 未コミット変更と初期テスト | 完了 | `7216a6d` |
| B Docker実機確認 | 完了 | `33eb5a2` |
| C ハンドブック実行 | 完了 | `def00b5` |
| D 同時実行の確認 | 完了 | `012605e` |
| E 異常な入力の確認 | 完了 | `94e3e13` |
| F/G 実LLM評価と失敗分類 | 評価完了、E1未達成 | `d22b735` |
| H 監査ログの確認 | 完了 | `3ea778e` |
| I 画面の安全確認と整理 | 完了 | `b0b911f` |
| J テスト速度の測定 | 測定完了、短縮なし | `2af9aa7` |
| K P1/P2設計メモ | 設計のみ完了 | `9cd801a` |

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q` → **180 passed, 436 subtests passed in 275.54s**。
- `git diff --check` → 成功。
- Docker検証 → smoke **8/8 OK**、外部接続拒否 **OK**、HTTP操作 **成功**、別DB復元 **成功**。
- 実LLM評価 → 36問を2回完走。game/math/historyの全分野合格はどちらの回も達成せず、E1 **未達成**。

### 見つけた不具合と対応
- Dockerの `docker compose cp` 後にDBが app UIDから読めない場合があり、所有者修正の復元手順を追加した。
- CLIの不正JSON・型違いが500になり得たため、400系の日本語エラーへ修正した。
- `visible`、`projects`、`proposals` 等の監査漏れを補い、テストと対応表を追加した。
- 実LLMの「正解を引用しない」「検索に届かない」「記録なしの誤判定」を分類した。

### 未解決・未検証
- E1は未達成。引用選択、記録なし判定、日本語の表記揺れ対応は改善案のままで未実装。
- 実ブラウザ、非開発者による手順書だけの実行、GPU/vLLM、実MCPクライアントは未確認。
- P1/P2のTLS、レート制限、CSRF、自動バックアップ、移行、削除等は未決定・未実装。
- 既存の別Dockerプロジェクトは操作していない。検証用プロジェクトは削除済み。

### 次に利用者が実行するコマンド

```bash
git status --short
~/.local/bin/uv run pytest -q
```

## 2026-12-29 作業A: 分野別の最終確認質問を固定

### やったこと
- `features/eval_domain_heldout.py` にゲーム・数学・歴史を各12問追加した。
- 各分野は記録あり8問、記録なし4問とし、`seed_domains/` の架空記録だけから正解を固定した。
- 既存36問と異なる言い回しを使い、題名の単純な転記を避けた。
- `eval --set domain-heldout` で選択できるようにし、質問者ごとの可視性と評価実行をテストした。
- 質問を作った者がseedの内容を知っている限界は残るため、完全な盲検評価ではない。

### 実行したコマンドと結果
- `~/.local/bin/uv run pytest -q tests/test_architecture.py tests/test_domains.py tests/test_evaluate.py`
  → **25 passed in 83.88s**。
- `~/.local/bin/uv run pytest -q` → **183 passed, 436 subtests passed in 305.07s**。

### 未解決・未検証
- heldout質問の実LLM値は、改善前の測定(作業B)まで未実行。

## 2026-12-29 作業B: 改善前の分野評価

### やったこと
- 作業Aのコミット `97a6890`、Ollama `qwen2.5:7b`、同一DBで `domain` と
  `domain-heldout` を各2回測定した。
- GPU空き7655 MiB、計算プロセスなしを確認した。
- heldoutは質問別の失敗内容を読まず、分野別の再現率、誤引用、記録なし成功だけを記録した。

### 実行したコマンドと結果
- `ollama pull qwen2.5:7b` → 成功。指定モデルを検証用Composeで利用可能にした。
- `docker compose -p labgraph-verify ... seed --reset` → 30ノード、42リンク。
- `seed-domains` → 4利用者、3プロジェクト、34ノード、36リンク。
- `eval --set domain` 2回、`eval --set domain-heldout` 2回 → **全4回完走、エラー0**。
- 詳細な集計は `docs/EVALUATION.md` の「作業B」に記録した。
- `~/.local/bin/uv run pytest -q` → **183 passed, 436 subtests passed in 303.42s**。

### 未解決・未検証
- 改善前のheldoutは2回とも全分野でE1基準未達。作業Cで採用基準と改善案を先に固定する。

## 2026-12-29 作業C: 改善案と採用基準の固定

### やったこと
- 開発用評価の失敗分類から、検索語展開、直接回答の引用選択指示、結果不足時の追加検索を
  順位付けした。
- 改善前 `domain` の2回平均(再現率0.7708、誤引用1.0、記録なし成功8/12)を基準として、
  再現率+0.10、誤引用非増加、記録なし成功非減少の採用条件を固定した。
- この時点ではコードを変更していない。

### 実行したコマンドと結果
- `git diff --check` → 成功。
- `~/.local/bin/uv run pytest -q` → **183 passed, 436 subtests passed in 327.71s**。

### 未解決・未検証
- 改善案の実装と比較測定は作業Dで行う。

## 2026-12-29 作業D-1: 検索語展開の比較

### やったこと
- `LABGRAPH_AGENT_QUERY_EXPAND=on` の一時実装で、空検索時のUnicode正規化と日本語重なり語検索を試した。
- 開発用 `domain` を同じモデル・DBで2回測定した。
- 基準値と同じだったため不採用とし、案1のコードを取り除いた。

### 実行したコマンドと結果
- 案1の対象テスト → **61 passed in 72.82s**。
- `domain` 2回 → 再現率 **0.7917 / 0.7500**、誤引用 **1 / 1**、記録なし **8/12 / 8/12**。

### 未解決・未検証
- 案1は不採用。案2「直接回答の引用選択指示」を次に試す。

## 2026-12-29 作業D-2: 引用選択指示の比較

### やったこと
- 既存の `LABGRAPH_AGENT_CITE_HINT=on` を実験条件として開発用 `domain` を2回測定した。
- 再現率の改善幅、誤引用、記録なし成功が基準を満たさないことを確認し、不採用とした。
- 引用指示の既定値はoffのまま変更していない。

### 実行したコマンドと結果
- `domain` 2回 → 再現率 **0.7917 / 0.7917**、誤引用 **1 / 2**、記録なし **5/12 / 5/12**。
- 採用基準 → **不合格**(再現率+0.10未達、誤引用増加、記録なし成功減少)。
- `~/.local/bin/uv run pytest -q` → **183 passed, 436 subtests passed in 318.60s**。

### 未解決・未検証
- 案2は不採用。案3「結果不足時の追加検索」を次に試す。

## 2026-12-29 作業D-3: 結果不足時の追加検索の比較

### やったこと
- `LABGRAPH_AGENT_RETRY_SEARCH=on` の一時実装で、検索結果が少ない場合の追加検索を試した。
- 開発用 `domain` を同じモデル・DBで2回測定した。
- 基準値と同じだったため不採用とし、案3のコードを取り除いた。

### 実行したコマンドと結果
- 案3の対象テスト → **62 passed in 70.30s**。
- `domain` 2回 → 再現率 **0.7917 / 0.7500**、誤引用 **1 / 1**、記録なし **8/12 / 8/12**。

### 未解決・未検証
- 3案とも不採用。採用状態は変更せず、作業Eの最終確認へ進む。

## 2026-12-30 作業E: 採用後の最終確認

### やったこと
- 不採用後のコード(コミット `1d95e3e`)で `domain-heldout`、`standard`、`fresh2` を各2回測定した。
- モデルは `qwen2.5:7b`。引用指示と事前実行はオフ。6回ともエラー0で完走した。
- `domain-heldout` は2回とも全分野がE1基準未満だった。追加の改善はしていない。
- `standard` は以前の 0.625 / 誤引用1 / 記録なし2/2 から下がっていない。
- `fresh2` は以前の 0.8125 / 誤引用1 / 記録なし3/4 から、両回とも 0.5625 / 誤引用2 / 記録なし1/4 に下がった。

### 実行したコマンドと結果
- 検証コンテナ内の `eval --set domain-heldout|standard|fresh2 --trace --commit 1d95e3e` を各2回実行。
- 開始 2026-12-30 03:19 JST、終了 03:31 JST、6回とも終了コード 0。
- 分野別の値は `docs/EVALUATION.md` の「作業E」に記録した。
- `UV_CACHE_DIR=/tmp/labgraph-uv-cache ~/.local/bin/uv run pytest -q`
  → **183 passed, 436 subtests passed in 327.57s**。

### 未解決・未検証
- E1は未達成。作業F以降の確認はこれから行う。

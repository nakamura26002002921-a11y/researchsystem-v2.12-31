# SECURITY — 守れること・守れないこと(PoC)

## 守れること
- **権限判定は `lib/` だけ**。Web・エージェント・MCP・CLI はすべて `features/commands.py` の `execute()` を通る。
- **見えない記録は存在しないのと同じ**: 検索・取得・来歴・近傍・エラーの全経路で、権限なしと不存在は同じ 404・同じ文言。IDはランダム(連番ではない)。
- **チャネル別の上限**: web / cli / import は restricted まで。agent / mcp は既定 internal(外部LLM経由の漏洩対策)。変更は環境変数での明示許可のみ。
- **LLM に権限判断をさせない**: 権限外のデータはツールが返さないので、プロンプトにも入らない。提案ノードの公開範囲は、ツールが返した全ノードからサーバーが最も厳しい値を計算する。
- 検索の事前実行を有効にした場合も、検索は `execute()` の `channel=agent` 経由で行い、同じ権限フィルタと本文の切り詰めを通る。既定はオフ。
- **エージェントは直接書き込まない**: 提案 → 依頼した本人が承認(承認時に権限を再確認)。
- **本文は命令ではない**: ツール結果は `data_not_instructions` で包み、システムプロンプトで明示。
- **LLM の接続先は通常 loopback / プライベートのみ**、リダイレクトとプロキシ環境変数は使わない。利用者が `openrouter` profile を明示した場合だけ `llm-egress` が OpenRouter へ中継する。
- **OpenRouter の外部送信**: `seed/` の架空データだけを送る。入力・出力は保存・学習に使われ得るため、実データ、秘密、個人情報は送らない。API キーはログ・ファイル・チャットに残さない。
- 外部送信は `LABGRAPH_ALLOW_EXTERNAL_LLM=fictional-data-only` の明示的なオプトインと `openrouter` profile が必要。送られる内容は質問と、ツールが返した記録の本文である。API キーは `app` コンテナの環境変数に載るため `docker inspect` で読める。無料モデルの入力・出力は保存・学習に使われ得るので、実データや非公開の研究データには使わない。
- **セッション**: HttpOnly / SameSite=Strict、トークンはハッシュで保存、7日。ログアウトで破棄。パスワードは scrypt+ソルト。存在しないユーザーでもダミー照合。
- **利用者管理**: 管理者CLIだけが利用者・プロジェクト・所属を管理する。`is_admin` は記録の閲覧権限を広げない。管理者以外の管理CLIは拒否し、Web・AI・MCPには管理ツールを公開しない。
- **パスワード変更**: Webでは現在のパスワードを再確認してから変更する。変更後は他のセッションと履歴を破棄し、変更したセッションだけを維持する。管理者の再設定・無効化では全セッションを破棄する。
- **Web**: 状態変更は JSON のみ(415)、CORS なし、Host は 127.0.0.1 / localhost のみ(421)、`/api` は no-store。画面は textContent のみ。ログアウト・401 でページ再読み込み。
- **削除なし**、`import_key` は取り込み専用、監査ログに本文は残さない。

## 監査ログの対応表(2026-12-29)

作業Hで、CLI・Web・AI・MCPが通るデータ操作と管理CLIを確認した。監査行には時刻、利用者ID、
チャネル、操作名、対象IDだけを保存し、本文・パスワード・セッショントークンは保存しない。

| 操作群 | 操作名 |
|---|---|
| 記録 | `search`, `get_node`, `create_node`, `update_node`, `visible`, `projects` |
| タスク | `tasks`, `set_task_state` |
| 議論・グラフ | `discuss`, `discussions`, `add_edge`, `neighbors`, `trace` |
| 提案 | `create_proposal`, `proposals`, `decide_proposal` |
| 取り込み・LLM | `import_md`, `llm_send` |
| 管理CLI | `admin_bootstrap`, `user_add`, `user_password`, `user_disable`, `project_add`, `member_add`, `member_remove`, `user_list`, `project_list` |
| バックアップ | `backup` |

`tests/test_audit_coverage.py` で全操作群を実行し、監査行のJSONに架空本文、パスワード、
`token_hash` が含まれないことを確認した。監査ログ自体の改ざん防止はPoCの対象外である。

## 守れないこと・限界
- CSRF トークンなし(JSON のみ + SameSite=Strict + CORS 不可に依存)。
- TLS なし、レート制限なし。LAN 公開は TLS と認証の見直しが前提。
- `labgraph.py` は `--user` を信用する(シェルを使える人は誰にでもなれる)。Web サーバーとオーケストレーターが利用者を決める前提で、PoC は1台のPC内で使う。
- 監査ログは同じ DB 内で改ざん防止なし。LLM の回答内容の正しさは保証しない(引用IDが今回の検索結果にあるかを確認するだけ)。
- MCP は `tests/test_mcp.py` で stdio クライアントから3つの読み取りツールを検証済みです。MCP の既定上限は `internal` で、`restricted` は明示設定時だけ許可されます。
- Docker Compose は構成と静的な A8 チェックを確認済みです。Docker デーモンが利用できない環境のため、実コンテナの起動、外部接続失敗、GPU と vLLM の実行は未検証です。
- 実 LLM は Ollama / qwen2.5:7b で検証し、記録あり8問の再現率 **62%**、誤引用1、記録なし2/2でした。OpenRouter の実モデル評価は API キーが必要なため未検証です。内蔵ブラウザではログイン、検索、チャット、提案、権限切り替えを確認済みです。別タブ切り替え時の focus イベント自動発火は未検証です。

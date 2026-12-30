# 旧版(src/labgraph, 約3,100行)からの作り直しについて

理由: ファイルが多く相互依存が強く、AI が全体を追えなくなったため。

| 旧 | 新 |
|---|---|
| `repo/` 12ファイル + `api/` 6 + `agent/` 4 + `cli.py` + `config.py` 215行 | `lib/` 8ファイル(合計約900行)。権限は `access.py` と `ops.py` のみ |
| Python の関数を import して呼ぶ | `python3 tools/xxx.py --user ... --json '{...}'` で呼ぶ(1ファイル=1機能、JSONで返す) |
| repo は commit しない・SAVEPOINT・Web側で commit | 1回のツール実行=1トランザクション(成功で commit、失敗で rollback)。SAVEPOINT 不要 |
| `LabGraphConnection` などの回避策 | 不要 |
| 自作の .env パーサ・HTTPクライアント | .env は10行、LLM は `openai` ライブラリ、Web は FastAPI |
| editable インストール(macOS で .pth が読まれない問題) | インストールしない(`package = false`) |
| API 層が repo を直接呼ぶ | Web もエージェントも `tools/*.py` をサブプロセスで呼ぶ(経路が1本) |

仕様は旧版と同じ(権限・ランダムID・提案の権限継承・取り込みの冪等性・引用検証・チャネル上限など)。
旧版のテスト(309件)の趣旨は `tests/` に引き継いだ(51件。権限の全組み合わせ表を含む)。

> 追記: 現在は `tools/*.py` をサブプロセスで呼ばず、`features/commands.py` の `execute()` を直接呼ぶ。現在の構成は `AGENTS.md` を参照。

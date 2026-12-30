# LabGraph 利用者ハンドブック(下書き)

この手順は、架空データを使うDocker Compose版の操作例です。実データ・実在の個人情報・秘密情報は入力しません。

## 1. 起動と最初の管理者

リポジトリのある端末で、初期パスワードを `.env` に設定します。値はこの文書やシェル履歴に書きません。

```bash
[ -f .env ] || cp .env.example .env  # 既存の .env は上書きしない
# .env の LABGRAPH_INITIAL_PASSWORD_SATO/SUZUKI/TANAKA を設定
docker compose up -d
```

確認状況: Docker Composeでの起動は **確認済み**。初期パスワードはシェル履歴やログに残さず、
`.env` の権限を `600` にします。実ブラウザでの確認は **未検証** です。

ブラウザで `http://127.0.0.1:8080/` を開き、`sato` でログインします。初期3利用者のうち最初の管理者を決めます。

```bash
docker compose exec app python labgraph.py admin-bootstrap --name sato
```

確認状況: `admin-bootstrap` は **確認済み**。既存のseed利用者を最初の管理者にできます。

## 2. 利用者と分野を追加する

管理者だけが次を実行できます。対話端末ではパスワードを表示しない入力欄へ2回入力します。
標準入力をパイプする非対話実行では、CLIが読む1行だけを渡します。次はbashでの例です。

```bash
read -r -s -p "nakamura のパスワード: " NAKAMURA_PASSWORD; printf '\n'
printf '%s\n' "$NAKAMURA_PASSWORD" | docker compose exec -T app python labgraph.py user-add --user sato --name nakamura
unset NAKAMURA_PASSWORD
docker compose exec app python labgraph.py seed-domains --user sato
set_password() {
  local name="$1" password
  read -r -s -p "$name のパスワード: " password; printf '\n'
  printf '%s\n' "$password" | docker compose exec -T app python labgraph.py user-password --user sato --name "$name"
  unset password
}
set_password aoki
set_password ito
set_password ueno
set_password mori
unset -f set_password
```

確認状況: 管理者による利用者追加、分野投入、4利用者のパスワード設定は **確認済み**。
`docker compose exec -T` と標準入力1行の方法を実機で確認しました。

分野データの所属は、aoki=ゲーム開発、ito=数学研究、ueno=歴史ゼミ、mori=数学研究と歴史ゼミです。

## 3. ブラウザで記録・タスク・議論を使う

1. 利用者のユーザー名と管理者から受け取ったパスワードでログインする。
2. 検索欄に短い語を入れ、記録を開く。「由来」で人作成かAI提案由来かを確認する。
3. 記録詳細の「議論」欄でタイトルと本文を入力し、対象についてコメントを追加する。
4. 「タスク」を開き、担当者・期限・公開範囲・初期状態を指定して作成する。担当者またはownerが状態を変更できる。
5. 「AIに質問」でワークフローを選び、質問例をクリックする。AIの提案は本人が内容を確認してから承認する。

記録が見えない場合、存在しない場合と同じ「指定された記録が見つかりません。」になります。権限外の記録IDを別の利用者へ渡さないでください。

確認状況: HTTPによるログイン、記録・タスク・議論・質問・提案承認は **確認済み**。
実ブラウザでの操作は **未検証** です。

## 4. バックアップと復元

管理者が新しいファイルへバックアップします。既存ファイルは上書きされません。

```bash
docker compose exec app python labgraph.py backup --user sato --out /app/data/backup-20261229.db
docker compose exec app python labgraph.py restore --from /app/data/backup-20261229.db --db /app/data/restored-20261229.db
```

バックアップをボリュームの外へ取り出す場合は、次のようにします。`docker compose cp` で戻した
ファイルはホストのUID・モードになることがあるため、非rootのapp(uid 10001)が読めるように
所有者を直してから復元します。

```bash
HOST_BACKUP_DIR=$(mktemp -d)
docker compose cp app:/app/data/backup-20261229.db "$HOST_BACKUP_DIR/backup.db"
docker compose cp "$HOST_BACKUP_DIR/backup.db" app:/app/data/backup-from-host.db
docker compose exec --user root app chown 10001:10001 /app/data/backup-from-host.db
docker compose exec app python labgraph.py restore \
  --from /app/data/backup-from-host.db --db /app/data/restored-20261229.db
docker compose exec --user root app mv /app/data/labgraph.db /app/data/labgraph-before-restore.db
docker compose exec --user root app mv /app/data/restored-20261229.db /app/data/labgraph.db
docker compose restart app
```

`labgraph.db` を移動する前にアプリへの操作を止め、切り替え後に再起動します。復元したDBの
セッションは空なので、全員が再ログインします。元のDBは `labgraph-before-restore.db` として
残るため、不要になった後に管理者が確認してから別途扱います。

確認状況: コンテナ内バックアップ、ホストへの取り出し、別DBへの復元、稼働DBへの切り替えは
**確認済み**。実機では `docker compose cp` 後に所有者を直す必要がありました。

## 検証状況

開発者以外による手順の実行は **未実施** です。実ブラウザの操作も **未検証** です。
Dockerでの確認結果とローカルの自動テスト結果は `docs/VERIFY.md` と `docs/PROGRESS.md` を参照してください。

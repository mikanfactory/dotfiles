# k9-botレビューの取得・待機・返信リファレンス

`review-k9` / `refine-loop` / `revise-loop` が共有する、GitHub API経由のk9-bot連携手順。
`{owner}` `{repo}` `{pr}` は実値に置換して使う。

## 1. k9-botの投稿先

| ソース | エンドポイント | 内容 |
|---|---|---|
| サマリ | `repos/{owner}/{repo}/issues/{pr}/comments` | 先頭行が `<!-- k9:summary reviews=N run=... -->`。続けて `<h2>Confidence Score: N/5</h2>`、状態行（`**[問題なし]**` / `**[要修正]** 未対応の指摘 N 件`）、指摘があれば `<h3>Findings</h3>`、`<h3>Summary</h3>`、末尾に `Reviews (N) · Last reviewed commit`。**指摘0件でも必ず投稿される** |
| インライン | `repos/{owner}/{repo}/pulls/{pr}/comments` | ファイル・行に紐づく指摘。先頭に優先度バッジ（`<img alt="P1" ...>`、P0〜P3）、本文に `**修正案**`、末尾に `<!-- k9:fingerprint=... -->`。指摘が無ければ0件 |
| レビュー | `repos/{owner}/{repo}/pulls/{pr}/reviews` | 多くは `state=COMMENTED` で `body` が空。**body空は完了判定に使わない** |

- bot判定は必ず `.user.login | test("k9-review"; "i")`（実際のログインは `k9-review[bot]`。case-insensitiveにする）
- `pulls/{pr}/reviews/{review_id}/comments` は `pulls/{pr}/comments` に包含されるため使わない
- **サマリを見ないとレビュー済みを検知できない**。指摘0件のPRではインライン0件・レビューbody空になり、サマリだけが唯一の完了シグナルになる
- 再レビュー時のサマリはリポジトリの設定（`summary_mode`）で2通りある。`repost`（既定）は**新しいサマリを投稿**して前のサマリを畳む（前のサマリの`updated_at`も変わる）。`edit` は**同じ`id`を編集**して`updated_at`だけ更新する。どちらも `reviews=N` が増える

### 1.1 レビューが始まる条件

k9-botは次のときに自動でレビューする。`/review` の投稿は不要。

- PRの作成・reopen・Ready for review → 全体のレビュー
- push → 前回レビューしたcommitからの差分レビュー

**Draft PRは自動ではレビューされない。** PRがDraftのときだけ、`/review` とだけ書いたコメントを投稿して起動する:

```bash
gh pr view "$PR" --json isDraft --jq '.isDraft'
gh pr comment "$PR" --body "/review"
```

- Draftでないのに `/review` を投稿すると、自動レビューに加えて同じcommitの全体レビューがもう一度走る。投稿しない
- pushを伴う場合は**push完了後に**投稿する（`/review` は投稿時点のheadをレビューするため）
- 本文が `/review` だけのコメントにしか反応しない。受け付けられるとコメントに 👀 が付く

## 2. スナップショット取得（差分検出の基礎）

3ソースを `種別<TAB>id<TAB>更新時刻` の行に正規化する。`--paginate` は行出力とは正しく組み合わせられる。

```bash
OWNER_REPO="{owner}/{repo}"; PR={pr}
STATE_DIR="${TMPDIR:-/tmp}/k9-$(echo "$OWNER_REPO" | tr '/' '-')-$PR"
mkdir -p "$STATE_DIR"

snapshot() {
  {
    gh api "repos/$OWNER_REPO/issues/$PR/comments" --paginate \
      --jq '.[] | select(.user.login | test("k9-review";"i")) | "issue\t\(.id)\t\(.updated_at)"'
    gh api "repos/$OWNER_REPO/pulls/$PR/comments" --paginate \
      --jq '.[] | select(.user.login | test("k9-review";"i")) | "inline\t\(.id)\t\(.updated_at)"'
    gh api "repos/$OWNER_REPO/pulls/$PR/reviews" --paginate \
      --jq '.[] | select((.user.login | test("k9-review";"i")) and (((.body // "") | length) > 0)) | "review\t\(.id)\t\(.submitted_at)"'
  } 2>/dev/null | sort
}
```

## 3. ベースライン記録

```bash
snapshot > "$STATE_DIR/baseline.txt"
wc -l < "$STATE_DIR/baseline.txt"
```

- 新規PR（初回レビュー待ち）は `: > "$STATE_DIR/baseline.txt"` で空にする
- 状態ファイルは **owner/repo と PR番号でスコープする**（固定名は別PR間で衝突する）

## 4. 完了待ちポーリング

**`Bash`ツールを `run_in_background: true` で実行する。** 条件成立またはタイムアウトで`exit`するため、完了時にハーネスが自動で通知する。foregroundの`sleep`はブロックされるのでバックグラウンド実行が必須。

```bash
for i in $(seq 1 30); do
  snapshot > "$STATE_DIR/current.txt"
  DIFF=$(comm -13 "$STATE_DIR/baseline.txt" "$STATE_DIR/current.txt")
  if echo "$DIFF" | grep -q '^issue'; then
    echo "K9_READY"
    echo "$DIFF"
    exit 0
  fi
  echo "poll $i: no change"
  sleep 30
done
echo "K9_TIMEOUT"
```

- 30秒 × 30回 = 最大15分
- `comm -13` の出力行が **新規id、または `updated_at` が変化した既知id**（＝再レビューによるサマリの投稿・編集）を表す
- 完了条件は差分に **`issue` 行（サマリ）が含まれること**。インラインはサマリより数秒早く投稿されるため、差分が出ただけで抜けるとサマリを取り逃がす

## 5. 本文の取得

`K9_READY` 後に本文を取得する。

```bash
# サマリ
gh api "repos/$OWNER_REPO/issues/$PR/comments" --paginate \
  --jq '[.[] | select(.user.login | test("k9-review";"i")) | {id, updated_at, body}]'
# インライン
gh api "repos/$OWNER_REPO/pulls/$PR/comments" --paginate \
  --jq '[.[] | select(.user.login | test("k9-review";"i")) | {id, in_reply_to_id, updated_at, path, line: (.line // .original_line), side, body, diff_hunk}]'
# レビュー（body非空のみ）
gh api "repos/$OWNER_REPO/pulls/$PR/reviews" --paginate \
  --jq '[.[] | select((.user.login | test("k9-review";"i")) and (((.body // "") | length) > 0)) | {id, state, body}]'
```

### 5.1 スレッド返信の見分け方

`in_reply_to_id` が `null` でないk9-botコメントは、既存スレッドへのk9-bot自身の返答（こちらの返信に対する再応答など）。新規の独立した指摘ではないため、**同じスレッドの流れとして読み**、返信する場合も同じスレッドへ返す。

## 6. サマリ本文の扱い

- 本文はHTML混在（`<h2>` `<h3>` など）で、`Confidence Score: N/5`・状態行・`Findings`・`Summary` を含む
- サマリが複数ある場合は、先頭行の `reviews=N` が最大のものを最新として読む（古いものは畳まれた過去のレビュー）
- `Findings` の各項目はインラインコメントへのリンク（`#discussion_r{id}`）を持つ。**リンク先のインラインと同じ指摘なので二重に数えない**
- **インラインに対応しない指摘が `Findings` や `Summary` に書かれていれば、それも分析対象に含める**。ファイル・行に紐づかないため「総括コメント」として扱う

## 7. k9-botへの返信

分析・修正が完了したら、**k9-botが投稿したコメントに限り**、対応可否と理由を返信する。

**返信先は `pulls/{pr}/comments/{comment_id}/replies` のインラインスレッドのみ。** PR全体へのコメント（`gh pr comment` / `issues/{pr}/comments`）で対応結果を投稿してはならない（唯一の例外は §1.1 のDraft PRでの `/review` 投稿）。

### 7.1 返信対象の判定

- **返信してよいのは `.user.login | test("k9-review";"i")` にマッチするコメントのみ**
- **人間のコメント・自分のコメント・他のbotのコメントには絶対に返信しない**
- 既に自分が返信済みのスレッドには再返信しない。自分のログインと `in_reply_to_id` で判定する:

```bash
ME=$(gh api user --jq '.login')
gh api "repos/$OWNER_REPO/pulls/$PR/comments" --paginate \
  --jq '.[] | select(.in_reply_to_id != null) | "\(.user.login)\t\(.in_reply_to_id)"' \
  | awk -F'\t' -v me="$ME" '$1 == me { print $2 }' | sort -u
```

出力に含まれる`id`のスレッドはスキップする。`gh api --jq` は `--arg` を受け付けないため、ログイン比較は`awk`側で行う。

### 7.2 インラインコメントへの返信（スレッド返信）

```bash
gh api --method POST "repos/$OWNER_REPO/pulls/$PR/comments/{comment_id}/replies" \
  -f body="$(cat <<'EOF'
**対応しました** — <何をどう直したかを1〜2文で>
EOF
)"
```

対応しない場合:

```bash
gh api --method POST "repos/$OWNER_REPO/pulls/$PR/comments/{comment_id}/replies" \
  -f body="$(cat <<'EOF'
**対応見送り** — <スキップの根拠を1〜2文で>
EOF
)"
```

### 7.3 サマリ・総括レビューには返信しない

サマリ（issueコメント）とレビュー本文はスレッド返信できないため、**返信を行わない**。

- **対応結果を集約したPRコメントを投稿してはならない。** インラインスレッドに返した内容と重複するうえ、PRのタイムラインを汚す
- サマリ本文の指摘は §6 のとおり**分析・修正の対象には含める**（返信先が無いだけで、指摘としては扱う）
- サマリ由来の指摘に対する対応可否と理由は、呼び出し元スキルの**ターミナル最終サマリでユーザーに報告する**
- インラインコメントが0件（サマリのみ）の場合、GitHubへの投稿は一切行わない

### 7.4 返信文のルール

- 日本語で書く
- 「対応しました」/「対応見送り」のどちらかを**必ず先頭に太字で書く**
- 理由は1〜2文。対応した場合は**何をどう直したか**、見送った場合は**なぜ不要と判断したか**を書く
- 謝辞・定型の挨拶・Claudeの署名は入れない
- 修正が**コミット・push済みの状態で**返信する（返信内容と実際のコードを一致させるため）

## 8. 落とし穴

- `--paginate` と `--jq '[...] | length'` は**併用不可**（ページごとに件数が出力され、複数行になる）。件数は行出力 + `wc -l` で数える
- `[ A ] || [ B ] && { ...; }` は使わず `if` 文にする
- bot判定は必ず `"i"` フラグ付き（`test("k9-review")` は case-sensitive）
- k9-botは **Draft PR を自動ではレビューしない**（§1.1 のとおり `/review` で起動する）
- サマリが付かずタイムアウトするのは、リポジトリでk9-botが無効・自動レビューを止めている・PRのauthorが除外対象・変更ファイルがすべてレビュー対象外、のいずれか。Draftでなければ `/review` を追加投稿せず、タイムアウトとして報告する
- 自分が投稿した返信は `pulls/{pr}/comments` にも現れるが、login フィルタで除外されるためスナップショットは汚染されない
- **対応結果の集約コメントをPRに投稿しない**。k9-botも人間も読む場所はインラインスレッド側であり、PRコメントは重複にしかならない

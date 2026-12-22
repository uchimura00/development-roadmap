## 運用

1. 作業前に `git remote get-url origin` と [案件設定](project.json) の `repository` を照合する。最新のmainと採用版のサブモジュールを使う。
2. 成果物の保存先は `documents`、条件付き・事象発生時のタスクの適用判断と理由は `applicability` に登録する。[判定記録](state.json) の `requirements` に要求IDと必要な版を登録する。草案・検証結果・承認は根拠を確認した範囲で記録する。
3. 日程と見積工数（時間）はタスク一覧で入力し、Roadmapで工程別に確認する。優先度はP0が最優先、P1が通常、P2が低。期限や工数の根拠と見直し条件はプロジェクト計画に記録する。
4. 未着手はBacklog、次に着手するものはTodo。作業を始めるときにIn progressへ移動する。担当者の割り当てでも自動移動する。追加分は「成果物タスク」フォームで既存タスクを選ぶ。
5. 途中のPRは本文の独立した行に `Refs #番号` を書く。途中のPRだけではStatusは変わらない。対象Issueを完了する最終PRだけ `Closes #番号` を使う。完了リンク付きの下書きPR・修正要求中はIn progress、レビュー可能なPRはIn review、Issueの完了時はDoneとなる。

### 最終PRと確定

同じタスクの全Issueと全要求の完了条件、成果物の差分、根拠を照合する。確認できた場合のみ、書き込み権限のある人が最新コミットの「Review changes」から、レビュー本文の先頭に次の形式で実際のIDと番号を記載する。自分のPRではCommentを使う。複数の対象がある場合は1行ずつ並べ、その後に根拠を書く。

```text
完了条件確認済み P01 #1
```

会話欄のコメントは対象外。コミット追加後はレビューをやり直す。マージ後は「Confirm reviewed tasks」のログとmainの判定記録を照合する。自動コミットを取り込んでから次の作業に進む。確定を記録したときだけ、共通側が改めて公開データの更新を依頼する。

Doneへの移動はIssueを閉じる。手動の完了だけでは確定しない。工程判定は対象版、判断者、判断の根拠と結果を別途記録してから専用Issueを手動で閉じる。要求ごとの個別記録、実測値や承認も自動補完しない。

### 保留・失敗時の確認

「Confirm reviewed tasks」でPR番号を空欄にして「確認のみ」を実行すると、初回PRの作成前でもProjectと判定記録の読み取りを確認できる。書き込みや公開の再実行は行わない。

- 未分類の警告が出たらフォームの「タスク」欄を修正する。カードが未分類なら編集時に補完する。分類済みのカードは手動設定を優先するため、分類を変える場合はProjectの工程・成果物・タスクとIssueのマイルストーンを照合する。
- 自動確定の保留時は、対象Issueの分類、同じタスクの残件、最新レビュー、適用判断、前提、要求別の記録を順に確認する。集計と判定の条件が異なるので、Actionsの成功だけで確定と判断しない。
- 一時的な障害の復旧後はActionsの「Confirm reviewed tasks」でmainとマージ済みPR番号を指定する。まず「確認のみ」で結果を照合し、反映可能ならチェックを外して再実行する。マージ後のレビュー追記は使えない。
- 確定済みで公開表示だけ古い場合、または判定記録のみを直接変更した場合は「Sync project」をmainで手動実行する。定期実行はない。集計できない案件は進捗の代わりに依存関係のみを表示する。

### Projectの初期設定

自動で作成したカンバンは優先度の昇順、Roadmapは開始日に「開始日」、終了に「終了日」を選び、日付欄を表示して工程別にグループ化する。変更はビューに保存する。Workflowsで追加時をBacklog、Sync with issue statusをオン、Pull request linked to issueをオフにする。

案件側のActions Secretは `PROJECT_SYNC_TOKEN`。Project編集、Issue更新、PR・レビュー読み取り、判定記録の書き込み、共通側の公開ワークフロー起動に使う。公開側の `PROJECT_READ_TOKEN` は対象Projectとリポジトリを読める状態にする。認証情報はファイルに保存しない。

## 共通定義の確認

案件ルートでPython 3.11の仮想環境を使う。初回のみ上の2行を実行し、採用版の依存ライブラリが変わった場合は2行目を再実行する。

```sh
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r .development-roadmap/process/requirements.txt
.venv/bin/python .development-roadmap/automation/evaluate.py --project .github/roadmap/project.json --state .github/roadmap/state.json
```

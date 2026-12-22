# Development Roadmap

アプリ開発の成果物と進捗を表示する静的な依存関係図です。共通の成果物名・タスク名・依存関係に、GitHub Projects の進捗と共通定義の判定を重ねて表示します。公開項目はプロジェクトごとに設定できます。

[ロードマップ](https://uchimura00.github.io/development-roadmap/) · [進捗を非表示にする](https://uchimura00.github.io/development-roadmap/?project=general) · [更新履歴](https://github.com/uchimura00/development-roadmap/actions/workflows/pages.yml)

## 共通ルールの正本

- [工程・成果物・タスク・依存条件と判定記録の形式](process/README.md) と [共通ルールのテンプレート](templates/AGENTS.md.template) をこのリポジトリで管理する。
- [要件定義のSkill](skills/requirements-engineering/SKILL.md) と [成果物レビューのSkill](skills/deliverable-review/SKILL.md) は同じ版を使用する。プロジェクト固有の要求・承認や調査結果は案件側で管理する。
- 案件の `processVersion` は [定義の版](process/VERSION) に合わせ、配布するコードとSkillはGitコミットで固定する。更新時は案件の設定と記録を新しい版で検証し、AGENTS.md の共通部分と固定コミットを一緒に更新する。案件固有の追記は保持する。
- 共通ルールを変更するPRでは、関連する定義・テンプレート・Skill・テストを合わせて見直す。[自動検査](.github/workflows/check.yml) で、公開データの形式と案件ごとの判定も確認する。

## 共通の図に進捗を重ねる

[共通定義](process/) から `python3 scripts/build_roadmap.py` で `public/generic.json` を生成する。7工程・10成果物・48タスク・7工程判定と264件の依存条件がどのプロジェクトでも共通。共通定義を変更したら再生成し、テストで差分がないことを確認する。すべてを別文書にする必要はない。「進捗を表示」で登録済みプロジェクトを選んでも、選択中のタスクと表示位置は保たれる。初期表示は登録順の先頭。URLに `?project=ID` を付ければ同じ進捗を共有できる。

同じ汎用タスクに複数のIssueを紐付けられる。実装を9件に分けている場合、実装のカードは1枚で、9件の進捗を集計する。カードから同じページの詳細表示に移り、「カンバン」で該当カードを絞り込める。直接リンクが有効な案件ではIssueや関連PRも番号から開ける。非公開リポジトリの閲覧にはGitHubでの権限が必要。

## 図の読み方

全体図は工程順に並び、上部の工程名から該当箇所に移動できる。企画に続いて要件定義、基本設計、詳細設計を扱い、その後の実装、試験・評価、リリースまで表示する。工程ごとに末尾に完了判定を配置する。計画と変更管理は「工程横断」にまとめる。各カードには共通IDと作業名、対応する成果物を記載する。`?project=general&node=R09` のようにIDを指定すると、その項目を直接開ける。同じ成果物に関する作業が複数の工程にまたがる場合もある。

- 全体図では全タスクを常に表示する。矢印は主な参照元から利用先に向かい、工程をまたぐ場合もタスク同士を直接結ぶ。タスクを選ぶと詳細を全幅で表示する。詳細の「全体図に戻る」「一覧に戻る」、図の余白のクリック、または Esc キーで元の表示へ戻る。ブラウザの戻る操作では、直前に見ていたタスクにも戻れる。
- 詳細の図は選択タスクと直接の参照元・利用先だけを矢印で結ぶ。タスク名を押すとその詳細に移動できる。「工程順」では全体図の工程・行・列と矢印の形式を保ち、無関係なカードと空の行・工程を省く。工程番号は全体図と共通で、同じ行の左右は作業の前後を意味しない。「関係別」では参照元と利用先を分け、それぞれ「着手時 → 着手・確定時 → 確定時 → 条件付き → 相互参照」の順にまとめる。タスク間の移動中は表示形式を維持する。URL に `&diagram=role` を付けると関係別で直接開ける。参照元は水色の左帯、利用先は紫の右帯、両方に当たるカードは両側の帯で区別する。細い枠線と進捗バッジはカンバンの色を示す。「条件」で参照内容を展開できる。同じ組み合わせの着手条件と確定条件は1本の矢印にまとめ、詳細には両方の理由・対象範囲・必要な状態や版を示す。工程判定には承認が必要。Issueの進捗と成果物の確定は別に扱う。
- 一覧では工程別に探せる。上部の工程名でその場所へ移動する。

## 検証する時期と目的

検証結果は両工程で「調査・検証記録」に残す。要件定義で確認できた条件は基本設計で再利用する。

- **要件定義「要求の実現可能性を検証する」**　利用シナリオと制約・前提条件をもとに、利用者に約束できる範囲を調べる。機能要件の確定前に着手できる。結果が判断を左右する場合に、業務ルール・機能要件・非機能要件に反映する。
- **基本設計「実現方式の技術的な不確実性を検証する」**　機能と品質の基準に沿って方式ごとの差を測り、採用判断の材料にする。要件定義時の試作で確認済みの項目は、条件の変更や追加の疑問がある場合に再検証する。

## 進捗管理

1. カンバンのカードで「工程」「成果物」「タスク」を選び、Status を変更する。下書きでも集計できる。
2. カンバンに合わせて未着手は緑、着手予定は青、進行中は黄、レビュー中は紫、完了はオレンジで示す。各状態には記号と文字も添える。全体と工程ごとのバーは、適用対象Issueの完了率を示す。適用未判定と対象外は分母・分子の両方から除き、凡例にそれぞれ件数を表示する。判定を使わない案件では集計対象の全カードを数える。タスクを選ぶと参照元と後続の作業を確認できる。関連カードへのリンクでカンバンを絞り込める。
3. Issueとの同期を有効にしたProjectでは、カンバンの列移動でIssue Statusが変わると自動で再集計する。Issue・PR・レビューの対象イベントでも更新する。下書きカードの移動、タスクの付け替えなどIssueに変更がない操作は [Update roadmap](https://github.com/uchimura00/development-roadmap/actions/workflows/pages.yml) の「Run workflow」で main を実行する。定期実行は行わない。開いたページは5分ごとに公開済みの集計を再取得する。この再取得でActionsは起動しない。

「タスク」と「工程判定」のどちらか一方を設定したアーカイブ外のカードが集計対象。工程の区分は public/generic.json のタスク定義に従う。複数のカードがあれば、全件完了で完了、それ以外は進行中、レビュー中、着手予定、未着手、状態未設定の順に表示する。未登録の枠は進捗率に含めない。図の線は参照関係の代表例で、着手を自動制限しない。

## 共通定義の判定

判定を有効にした案件では、集計時に案件の main の同一コミットから `.github/roadmap/project.json` と `state.json` を取得し、`automation/evaluate.py` で全要求を評価する。共通定義の採用版と案件の一致を確認する。公開するのは適用区分、着手・確定可否、草案の有無、確定済みかどうか、不足条件の種類と参照元の共通ID。要求ごとの記録、理由の自由記述、証跡は公開しない。

- 色付きのステータスはカンバンの進捗。着手予定（Todo）は作業の予定を示す。着手可能かは共通定義の判定で確認する。
- 対象外・適用未判定を先に区別する。着手保留の理由は確定時にも必要なため、着手欄に一度だけ示す。着手条件を満たした草案があり確定条件が不足しているときは「確定保留」、条件が揃っても確定記録がなければ「確定可能」と表示する。
- 「要再確認」は更新順による注意。判定記録で確定済みでも表示されることがある。判定記録の自動コミット後は共通側が再集計を依頼する。記録を手動で直接編集した場合や再集計が失敗した場合は Update roadmap を実行する。

## 完了後の確認

完了したタスクについて、確定時に必須の参照元が未完了なら「前提未完了」、その更新がタスクの最終更新より後なら「要再確認」と表示する。条件付きの参照元が後から更新された場合は適用条件の確認を促す。着手時だけの参照元を確定の必須条件には含めない。完了した参照元を経由する間接の関係も確認する。未登録の枠は対象外。警告は進捗に加算せず、カンバンの状態も変えない。

タスクの更新時刻には、Issue本文の編集、クローズ、Statusの更新、関連PRのマージのうち最新の日時を使う。同じタスクに複数のカードがあれば最後の更新を採用する。参照元に新しいマージがあれば再確認が必要になり、利用先の更新が追いつくと表示が消える。変更の意味は自動判定しない。

対象はIssueと同じリポジトリの既定ブランチにマージされ、GitHubの完了リンク（`Closes #123` など）があるか、PR本文で行頭に `Refs #123` と明記されたPR。複数指定は `Refs #123, #456` と書く。単なる言及、コメント、未マージのPRは対象外。`Refs` はIssueを自動で閉じない。

### 変更の影響を記録する

対象タスクの「変更の影響を確認」から参照元を選び、「影響なし」「要修正」「対応済み」のいずれかを選ぶ。記録用の行をコピーし、**利用先のIssue** の新規コメントの先頭に貼る。2行目以降には確認した内容と理由、対応した場合はPR番号などを記す。複数Issueに分かれたタスクは、タスク全体を確認してからいずれか1件に記録する。

- 記録行の形式は `roadmap-impact 参照元ID 利用先ID 参照元の版 判定`。GitHubにコメントした時点で記録が残る。公開ページで選択しただけでは保存しない。
- リポジトリへの書き込み権限を持つ人の同じ組み合わせ・同じ版への最新の有効な投稿を使う。判定の変更は新しいコメントで行う。「要修正」は修正後に改めて確認する。記録者・理由・時刻はGitHubに残り、公開するのは判定、タスクID、版の識別子、対象のIssue番号のみ。
- 参照元のIssue本文・完了・Status・関連PRのマージ・対象Issue構成が変わると以前の記録は無効になる。別のタスクだけの更新では無効にならない。未完了の必須条件は解除できない。工程の承認や判定記録は変更しない。
- `issue_comment` 連携がある場合は自動集計する。ない場合は Update roadmap の Run workflow を使う。履歴は元のIssueで参照できる。

### 影響記録機能を使用しない案件での確認手順

1. 警告の付いたタスクを選び、「完了後に更新」にある参照元と既存の成果物を照合する。複数あれば参照元から順に確認する。
2. 修正が不要なら番号のリンクか「カンバン」から、警告の付いたタスクのIssueを開く。本文に確認した内容と結論を追記して保存する。例として「利用者の役割と照合し、登録手順に変更がないことを確認した」と書ける。コメントだけでは更新されない。
3. 修正が必要なら成果物を直し、PR本文に `Refs #123` を付けてマージする。Issueを再オープンして作業する場合は `Closes #123` で完了に戻せる。

同期後に再集計される。参照元が未完了の場合は「前提未完了」の表示が残る。

## 同期と検証

ステータスの色は GitHub Projects の Status に合わせて public/style.css に定義している。カンバンの色を変更した場合は同じ色に更新する。

Update roadmap は main での手動実行、連携元からの workflow_dispatch、公開ファイル・集計処理・テストの変更で動作する。Actions の集計スクリプトは一時ディレクトリに `process/requirements.txt` の依存を導入する。インストール用プロセスには認証情報を渡さない。ビルド時に GitHub Projects を直接読み取り、全プロジェクトの集計を検証してから Pages に公開する。進捗のコミットは作成しない。

Actions Secret の `PROJECT_READ_TOKEN` は集計ステップだけで使用する。対象の Project と紐づく非公開 Issue を読み取れる権限が必要。個人所有の Project と非公開 Issue を組み合わせる場合は専用の期限付きトークン（classic）の `read:project` と `repo` を使用する。[repo は書き込みも可能](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps)なので、トークンの値はログやリポジトリに残さず、ワークフローと集計コードの変更を確認する。Issue 本文・タイトル・担当者は取得しない。明示的な参照の判定に限り、候補となる未完了・マージ済みPRの本文をメモリ上で照合する。Issue・PRのタイトルや本文、個別の更新日時は公開しない。読み取れない項目、空の集計、タスク名の不一致などがあると、その案件だけを取得不可とし、他の案件を公開する。取得不可の案件は理由や旧データを含めず依存関係だけを表示する。公開先の重複など一覧全体の不整合や全件の取得失敗時はデプロイを中止する。

テストはオフラインで実行できる。実データの取得には、対象を読み取れる GitHub CLI のログインが必要。

```sh
python3 -m pip install -r process/requirements.txt
python3 -m unittest discover -s tests
node --test tests/*.test.js
python3 scripts/export.py
python3 -m http.server --bind 127.0.0.1 --directory public 8276
```

## 新しい個人プロジェクトの初期構築

Git、認証済みの GitHub CLI、Python 3.11 以降と `process/requirements.txt` の依存を使用する。共通リポジトリの配布済みコミットから実行する。まず以下のように作成計画を確認する。

```sh
python3 automation/initialize.py OWNER/sample-app --slug sample-app --title "Sample App" --directory ../sample-app
```

- 同じコマンドに `--apply` を追加すると、個人の新規非公開リポジトリとProject、カンバン・Roadmap・タスク一覧・Projectの運用ガイド、開始日・終了日・見積工数（時間）・優先度、5列のStatus、工程・成果物・タスク・工程判定、8つのマイルストーンと初期Issueを作成する。既存の案件ディレクトリは使用しない。非公開の空リポジトリを別途用意した場合は `--empty-repo-id 数値ID` で指定できる。
- 公開Projectを希望するときだけ `--public-project` を指定する。公開Pagesへの登録は別に選ぶ。既定は登録なし。`--catalog counts` は件数と更新順、`--catalog details` は判定とIssue・PRの番号・リンクも含め、公開用の設定ファイルに追記する。公開する前に集計結果・表示内容を確認し、共通リポジトリの変更をコミットしてpushする。
- 初期化は1つの共通タスク・工程判定に1件のIssueを対応付ける。条件付き作業は未判定で開始する。別案件の確定記録や承認、要件本文は複製しない。同期の開始前にIssueを登録し、旧案件の進捗と混ざらないようにする。
- 通信などで中断した場合は、同じディレクトリ・同じ引数で再実行する。`.git/roadmap-init.json` と既存のIssue末尾にある識別子を参照する。別のIssueの混在や初回push後の再初期化は拒否する。
- 採用版をGitサブモジュールで固定し、AGENTS.md と2つのSkill、Issue・PRテンプレート、連携用のActionsを準備する。初回は案件側で `git submodule update --init` を実行する。共通リポジトリをフォークして使用する場合は `--shared OWNER/REPO` を指定する。
- Actions Secretの値は生成・転送しない。下記の同期設定を確認し、案件の `PROJECT_SYNC_TOKEN` を登録する。公開側の `PROJECT_READ_TOKEN` にも新規案件の読み取り権限が必要になる。作成後に[画面で行う仕上げと接続確認](templates/operations.md)を行う。APIで作成するビューとは別に、Roadmapの日付・工程、カンバンの優先度順、組み込みワークフローを画面で設定する。

## プロジェクトを手動で追加する

1. GitHub Projects に単一選択の「タスク」を作り、選択肢を `process/tasks.json` のタスク名に合わせる。工程判定を集計する場合は単一選択の「工程判定」欄を用意し、`process/gates.json` の名前を使う。Status は Backlog、Todo、In progress、In review、Done を使用する。公開用の集計では Todo を従来の Ready と同じ「着手予定」にまとめる。
2. 公開してよいプロジェクト名とURLを `public/projects.json` に登録する。id、board、progress はそれぞれ一意にする。general は進捗非表示用。初期登録時の更新を警告から除外する場合だけ、baseline にタイムゾーン付きの集計開始日時を設定する。

```json
{
  "id": "example",
  "name": "サンプル",
  "board": "https://github.com/users/example/projects/1",
  "progress": "progress-example.json"
}
```

3. 初期設定では進捗の件数・タスクの更新順・集計時刻を公開する。判定と直接リンクを追加する場合は、公開を許可したリポジトリだけを `repository` に `owner/repo` 形式で指定する。案件設定の project と repository は登録値に合わせ、トークンにファイルの読み取り権限を付ける。対象のIssueと同じリポジトリの既定ブランチに対する完了リンクまたは明示的な Refs のあるPR（オープン・マージ済み）を紐付ける。非公開でもURLと番号は誰でも取得できる。成果物は公開してよい相対パスを `documents` 配列に列挙し、案件設定に対応付けがあり main に存在するものだけをリンクする。
4. 読み取り権限を確認し、`python3 scripts/export.py` で全設定と件数を検証する。
5. Issue・PRも同期する場合、連携元の設定と呼び出しを次の手順で追加する。

## カンバンの自動更新を使う

同じ所有者のリポジトリとProjectで、各列の名前をIssue Statusに合わせる。既存のカードとIssueの進捗を照合し、Projectの Workflows → Statuses → [Sync with issue status](https://docs.github.com/en/issues/tracking-your-work-with-issues/learning-about-issues/about-issue-statuses#syncing-statuses-with-projects) をオンにする。既存の差異は自動解消されない。Doneへの移動はIssueを閉じ、Doneから作業中の列に戻すと再オープンする。

GitHubがカンバンとIssueを双方向に同期する。`issues.status_changed` ではカンバンに書き戻さず再集計を依頼する。開閉を伴う場合は closed / reopened 側で処理する。Todo を使用するProjectでは再オープン時の移動先を維持する。旧設定の Ready も利用できるが、同名のIssue Statusがなければその列への移動では通知されない。

標準の Pull request linked to issue はオフにする。途中PRの `Refs` は進捗を移動しない。作業開始時は担当者を設定するか In progress に移動する。完了リンクのあるPRの状態は共通側で扱う。

共通の同期処理は `automation/sync.py`、テストは `tests/test_sync.py`、実行手順は `.github/workflows/sync-project.yml` に置く。呼び出し元のリポジトリでジョブが実行される。Issue名、本文、カードのID、認証情報は公開データに含めない。

連携元の main に置くファイルは以下の3つ。設定の書式は [テスト用の設定例](tests/test_sync.py) の `write_project` を参照する。

- `.github/roadmap/project.json` にリポジトリ名、Project ID、フィールドとステータスのID、`stagesFile` に `stages.json` を指定する。
- `.github/roadmap/stages.json` に成果物フィールドのID、各タスクの選択肢IDと工程名、成果物と工程の選択肢IDを設定する。
- `.github/workflows/project.yml` から必要なイベントで共通ワークフローを呼ぶ。下記の `COMMIT_SHA` は確認済みの40桁のコミットSHAに置き換える。連携元の Actions Secret `PROJECT_SYNC_TOKEN` にはProject編集、Issue更新、PR読み取り、このリポジトリの Update roadmap 起動に必要な権限を設定する。

```yaml
name: Sync project
on:
  issues:
    types: [opened, assigned, reopened, closed, edited, status_changed]
  pull_request_target:
    branches: [main]
    types: [opened, edited, reopened, ready_for_review, converted_to_draft, closed]
  pull_request_review:
    types: [submitted, dismissed]
  workflow_dispatch:
permissions:
  contents: read
jobs:
  sync:
    uses: uchimura00/development-roadmap/.github/workflows/sync-project.yml@COMMIT_SHA
    secrets:
      PROJECT_SYNC_TOKEN: ${{ secrets.PROJECT_SYNC_TOKEN }}
```

同期処理は呼び出しで指定したコミットから、設定は連携元の main から取得する。PRで提案されたコードは実行しない。同期後に Update roadmap を起動し、各Projectを再集計する。手動実行時には状態を変更しない。フォームを使わず未分類のまま作成したIssueは警告し、本文の「### タスク」の次の行にタスク名を記入した時点で未分類のカードを補完する。既に分類済みのカードの手動指定は維持する。定期実行は行わない。

共通処理を変更するときは `python3 -m unittest discover -s tests` を実行し、各連携元の `uses` のSHAを更新する。公開ページの表示だけを変更した場合、SHAの更新は不要。

## 最終PRの確定と再集計

案件側は [呼び出し設定](templates/confirm.yml.template) と同じ版のサブモジュールを使う。共通の [確定処理](.github/workflows/confirm-reviewed.yml) が最新レビュー、完了リンク、同タスクの全Issue、判定条件を照合し、変更のあったときだけ判定記録をコミットして公開更新を依頼する。案件側のトークンには判定記録の書き込みも必要。ページ更新の処理は共通側に置く。

分類のないカードは警告し、対象タスクをフォームから特定できるときはそのタスクの確定のみを保留する。分類が不明なカードを完了の根拠には使わない。読み取り不能や矛盾する分類は自動確定を止める。再確認や復旧の手順は[案件用の運用手順](templates/operations.md)を参照する。

# 開発プロセスの共通定義

[VERSION](VERSION) と下表の5ファイルが共通定義の正本。初版は7工程、10成果物、48タスク、264件の依存関係、7つの工程完了判定を収録する。
48タスクの内訳は共通27、条件付き19、事象発生時2。工程をまたぐプロジェクト計画は DOC-09、調査・検証記録は DOC-10 に対応する。

[共通定義の例](examples/process.json)では、業務ルールの草案を使って機能要件を書き始め、合意後に確定する流れを示す。
[案件設定の例](examples/project.json)には、利用する版、成果物の参照先、適用判断を置く。
[判定記録の例](examples/state.json)は、上記5ファイルの正本と案件設定の例を使って実行できる架空の記録。
`python3 scripts/build_roadmap.py` が上記5ファイルと版番号から `public/generic.json` を生成する。GitHub Projects の「タスク」「工程判定」は共通定義の名称で集計し、状態の同期と成果物の確定を区別する。

## 読み込み時の構造

[process.schema.json](schemas/process.schema.json) が共通定義の入口。
読み込み時に各配列をファイル名から拡張子を除いたキーに格納し、`VERSION` の末尾の改行を除いた値を `version` とする。
結合済みのファイルは保存しない。配列の順番は着手順を制限しない。

| 配列と保存先 | 1件のスキーマ | 責務 |
|---|---|---|
| [phases.json](phases.json) | [phase](schemas/phase.schema.json) | 工程の目的、入力、決定する事項、後工程に委ねる事項、完了判定ID |
| [deliverables.json](deliverables.json) | [deliverable](schemas/deliverable.schema.json) | 成果物の読者、構成要素、対象外、品質基準 |
| [tasks.json](tasks.json) | [task](schemas/task.schema.json) | 工程、更新する成果物、適用条件、作業範囲、完了条件、レビュー観点 |
| [dependencies.json](dependencies.json) | [dependency](schemas/dependency.schema.json) | どこから何を、いつ、どの範囲と版で参照するか |
| [gates.json](gates.json) | [gate](schemas/gate.schema.json) | 工程全体で確認する基準と承認の要否 |

IDは[共通の型](schemas/common.schema.json)に従う。表示名や並び順を変更してもIDは維持する。
`PH-02` は工程、`DOC-02` は成果物、`R05` はタスク、`G02` は工程完了判定を表す。
成果物は複数工程で更新できる。タスクの `deliverables` に更新する成果物IDを列挙する。
工程と完了判定の対応は `phase.gate` に置く。

- `required` は共通作業。適用条件の `when` は付けない。
- `conditional` は条件付き。適用条件を `when` に書く。
- `on-event` は事象発生時のタスク。発生のきっかけを `when` に書く。
- 工程横断の `M01`・`M02` は `phase: null` とする。成果物の `DOC-09`・`DOC-10` と区別する。

## 着手・確定・完了を区別する

依存関係は `from`（参照元）から `to`（利用先）に向かう。どちらにもタスクIDまたは完了判定IDを指定できる。
同じ組み合わせでも、着手時と確定時に必要な状態が異なる場合は2件に分ける。

| timing | 用途 | requiredState |
|---|---|---|
| `start` | 着手時に確認 | `draft`（利用可能な草案）、`confirmed`（確定）、`verified`（検証による裏付け） |
| `finalize` | 確定時に確認 | `confirmed` または `verified` |
| `reference` | 参考情報 | 状態・結果・版による制限は指定しない |

`scope` は `project`（案件全体）、`affected-requirements`（関連する要求のみ）、`release`（提供対象版）のいずれか。
参照元が条件付きでも、対象外と未判定を混同しない。必要な判断が未判定の場合は確定を保留する。
自分自身の成果の品質は `completionCriteria` で確認し、依存先が揃っただけで Done にしない。

初版では着手77件、確定187件を定義する。`reference` は将来の参考情報に利用できる。各工程の完了判定では判断者による合意を確認する。
既存のレビューや合意記録を利用できる。工程完了前も、対象タスクの着手条件が揃えば次工程の草案は作成できる。

| 判断の例 | 適用する条件 |
|---|---|
| 要件の確定 | R09 の結果は、検証対象の要求に関係する範囲で照合する。実現困難を記録した場合も検証作業は完了できる。 |
| 方式の選定 | R10 の受入条件が候補の採否を変える場合だけ B03 の確定を待つ。 |
| 画面の試作 | B11 の草案で B12 を開始し、評価が必要な場合はその結果を B11 の確定に使う。 |
| 試験と提供 | T02 の試験結果と T04 の評価、L03 の承認と L04 の提供について、それぞれ対象版が一致することを確認する。 |

適用する範囲と `when` の成否は案件ごとに確認する。条件の文章だけから機械的に推定しない。
不具合対応 T03 と変更管理 M02 は事象ごとに対象IDと版を特定する。変更の影響先は案件の参照関係から求める。

- 検証記録が確定していればよい場合は `confirmed` を使う。実現困難という結果も判断材料にできる。
- 保証の根拠が必要なら `verified` と `requiredOutcome: "supports"` を組み合わせる。⑤.5の `requireSupportingEvidence` はこれに統一した。要求、観測項目、利用条件、対象環境が合う肯定的な根拠を照合する。
- 承認が必要なら `confirmed` と `requiredOutcome: "approved"` を使う。見送りの決定では提供できない。
- `release` の着手・確定には `versionPolicy: "same-build"` が必須。文書の確認版に依存する場合は他の範囲で `reviewed-revision` を指定できる。

例えば提供前の承認には、以下の依存を使う。

```json
{
  "from": "L03",
  "to": "L04",
  "timing": "start",
  "applicability": "required",
  "scope": "release",
  "requiredState": "confirmed",
  "requiredOutcome": "approved",
  "versionPolicy": "same-build",
  "reason": "承認を受けた版だけを提供する。"
}
```

## プロジェクト側の情報

[project.schema.json](schemas/project.schema.json) は導入後の案件設定の形式。
`processVersion` は採用する共通定義の `version` を指定する。スキーマ形式の版は `$id` の `v1` で区別する。
`documents` は成果物IDから保存場所への対応、`applicability` はタスクIDから案件別の判断への対応を表す。
`applicable`（適用）と `not-applicable`（対象外）は理由が必須。条件付きタスクの未登録は `undecided`（未判定）として扱う。
既存のGitHub接続設定と同居できる。Issue番号、進捗、具体的な要求や実測値を共通定義に入れない。

## 共通定義を検証する

[検証コマンド](../automation/validate.py) は入力を読み取り、成功時は終了コード 0、定義やファイルの不備があるときは 1 を返す。
リポジトリのルートで、Python 3.11 と [検証用ライブラリ](requirements.txt) を使う。uv がある場合は以下を実行する。

```sh
uv run --python 3.11 --with-requirements process/requirements.txt python automation/validate.py
```

案件設定も確認するには末尾に `--project process/examples/project.json` を追加する。
別の版を検査するには `--process-dir <ディレクトリ>` で VERSION と5ファイルの保存先を指定する。
スキーマは常にこのリポジトリの `process/schemas/` を使う。検証処理は GitHub へのアクセスやファイルの更新を行わない。

| 検査 | エラーになる例 |
|---|---|
| 読み込み・形式 | ファイル不足、同一オブジェクト内のキー重複、必須項目の欠落、確定条件に草案を指定 |
| ID・対応関係 | 名前の異なる同一ID、存在しない工程・成果物の指定、工程と完了判定の対応が一対一でない |
| 依存関係 | 参照切れ、自己参照、同じ `from`・`to`・`timing` の重複、着手や確定を妨げる循環 |
| 案件設定を指定した場合 | 版の不一致、未定義の成果物・タスクID、共通作業を対象外に設定 |

形式を確認した後、IDと参照、循環、案件設定の順に検査する。エラーの配列番号は 0 から始まる。
タスクと工程完了判定をそれぞれ「着手 → 草案 → 確定」に分け、`draft` は草案、`confirmed` と `verified` は確定を起点にする。
`reference` は循環判定から除く。条件付きの依存はすべて同時に成立すると仮定し、最初に見つけた循環を表示する。
条件が排他的であっても、そのことを `when` の文章から推定しない。

例えば B11 の草案で B12 を始め、B12 の評価を受けて B11 を確定する流れは成立する。
B12 の着手に B11 の確定を求めると、次の経路で進めなくなる。

```text
B11.確定 → B12.着手 → B12.草案 → B12.確定 → B11.確定
```

案件の成果物の実在、検証記録の内容、承認、ビルドの一致、個別の着手可否や完了はこのコマンドの判定範囲外。
未登録の条件付きタスクは未判定のまま許容する。

## 案件の着手可否と確定可否を判定する

[判定コマンド](../automation/evaluate.py) は、共通定義、案件設定、[判定記録](schemas/state.schema.json)を検査してから、
タスクと工程完了判定ごとに結果と保留理由を出力する。各案件では `project.json` と `state.json` を案件側に保存する。
ファイルの実在確認、検証やレビューの実施、Issue・PR の取得、ステータスの変更は行わない。

リポジトリのルートで次を実行する。

```sh
uv run --python 3.11 --with-requirements process/requirements.txt python automation/evaluate.py \
  --project process/examples/project.json --state process/examples/state.json --node R05
```

例では、通常終了後の復元を確認済みで、強制終了後の復元は判定不能と記録している。

| 末尾に追加する指定 | R05 の着手 | R05 の確定 | 理由 |
|---|---|---|---|
| 指定なし | 可 | 保留 | 全要求のうち REQ-02 の根拠が不足 |
| `--requirement REQ-01` | 可 | 可 | 通常終了後の復元に対する肯定的な結果がある |
| `--requirement REQ-02` | 可 | 保留 | 通常終了後の結果を強制終了後には流用できない |

`--node` を指定すると、着手・確定ごとの理由と根拠を表示する。省略すると全タスクと全工程完了判定の要約と保留理由を表示する。別の定義を読む場合は `--process-dir` を指定する。
`--json` で機械処理用の結果を取得できる。判定が完了すれば保留や対象外を含めて終了コードは 0。入力不備は 1、引数の誤りは 2。

### 結果の読み方

| `nodes[ID]` の項目 | 意味 |
|---|---|
| `applicability` | 適用・対象外・未判定。対象外と未判定では着手・確定ともに不可 |
| `canStart` | 着手条件を満たしている。着手済みでも条件を満たしていれば真 |
| `draftAvailable` | 着手条件を満たし、利用できる草案または確定記録がある。提供版の成果は対象ビルドとの一致も必要 |
| `canFinalize` | 着手と確定の依存条件に加え、自分の成果、完了条件、必要な承認などを確認できた |
| `confirmed` | 確定可能で、案件にも `state: confirmed` の記録がある。後続の確定条件にはこの結果を使う |
| `startBlockers`・`finalizeBlockers` | 保留理由のコード、参照元ID、対象要求ID、説明。確定の保留理由には着手の不足も含む |
| `applicabilityReason`・`applicabilityRef` | 案件でタスク自体の適用判断を記録した場合の理由と参照位置 |
| `conditions` | 着手・確定で評価した依存条件と自身の完了条件の内訳。対象外・未判定のタスク自体では空配列 |

例えば REQ-01 の R05 は確定可能だが、案件の記録は草案のため `confirmed` は偽。
過去に確定した成果も、参照元の版が変わり再確認が必要になった場合は後続の確定条件を満たさない。
保留理由に参照元IDが出た場合は、そのIDを `--node` に渡すとさらに前の不足を確認できる。

### 判定の根拠をたどる

両 Skill の `eligibility.conditions` と判定コマンドの `nodes[ID].conditions` は同じ内容。
`timing`、`source`、`requirement` で着手・確定、参照元、対象要求を確認する。`dependency` がない項目はそのタスク自身の完了条件を表す。

| `status` | 読み方 |
|---|---|
| `satisfied` | 条件を充足。`code: verified` の場合に限り、指定した全観測条件で肯定的な検証結果がそろった |
| `not-applicable` | 今回の判定から除外。`reason` と `ruleRef` で判断理由を確認する。検証成功を意味しない |
| `blocked` | 条件を満たせない。`message` と照合した記録・版を確認する |
| `undecided` | 条件を適用するか未判定。決まるまで保留 |

例えば R05 の REQ-01 は、R09 の現行版と確認版がともに r3 で、通常終了後・端末Aの結果を `state#/evidence/0` で確認できる。
R04 では同じ R09 が対象外で、理由は `state#/dependencies/R09:R04:finalize` にある。どちらも確定可能だが、復元の検証結果を根拠にしているのは前者だけ。

- `recordRef` は参照した成果の記録、`ruleRef` は適用判断や確認版の記録を示す。適用判断と参照元の設定が矛盾する場合は `sourceRef` と `sourceReason` も確認する。
- 検証結果を照合した場合は `checks` に全観測条件を返す。`result` は肯定・否定・判定不能・記録なし・結果不一致（`supports`・`refutes`・`inconclusive`・`missing`・`conflict`）。`matches` には要求・参照元・版・観測項目・条件・環境が一致した記録の位置と結果だけが入る。
- `state#` は判定時の案件記録、`project#` は案件設定を指す。`#` の後は JSON Pointer で、配列は0始まり。記録の並べ替えや更新後は再判定して参照位置を取り直す。

### 案件ごとに用意する記録

判定記録の最小形は `{"project":"example","processVersion":"0.1.0","nodes":{}}`。
案件設定と `project`・`processVersion` が一致する必要がある。運用中の記録をこの共通リポジトリに含めない。

| 項目 | 記録内容 |
|---|---|
| `nodes` | IDごとに `state`（`draft` または `confirmed`）と、担当者が完了条件を確認した結果 `criteriaMet` を記録する。成果未作成のIDは省く |
| `dependencies` | `参照元:利用先:timing` ごとの判断。例えば `R04:R05:finalize` の `reviewedRevision` に、利用側で確認した R04 の `revision` を入れる |
| `requirements` | 対象要求IDを列挙する。各要求に固有の `nodes` と `dependencies` は同じIDの共通記録を丸ごと置き換える。共通のままなら `{}` |
| `evidence` | 検証元ID、検証記録の版、要求ID、観測項目、利用条件、対象環境、結果 |
| `build` | 今回の試験・提供対象版。対象版に関係する各成果や承認の `nodes[ID].build` と照合する |

- 条件付き・事象発生時の作業の適用判断は `project.json` の `applicability` に置く。工程の判定はこの判断を引き継ぐ。
  その他の条件付き依存は `state.json` の該当する依存に `applicability` と `reason` を記録する。参照元が対象外なら、明示的に必要とした場合を除きその条件付き依存を外す。必要な判断の未記入は保留になる。
- 要求別に変更できる依存は `affected-requirements` のみ。案件全体・提供対象版への依存と工程完了判定は、要求を絞って表示しても全要求を照合する。
- 検証による裏付けが必要な依存では `checks` に観測項目・条件・環境の組を列挙する。各組について同じ検証元・版・要求の結果が `supports` のみなら通過する。記録なし、`refutes`、`inconclusive`、結果の矛盾は保留になる。
- 承認が必要な工程は `decision: approved` を求める。L03 は `rejected`（見送り）でも判断作業を確定できる。L04 の提供には対象ビルドへの承認が必要。
- 適用した事象発生時のタスクには `events` を記録する。各事象の `id`、対象 `target`、発生時の版 `version`、処置済みかどうか `resolved` が必要。未登録や未処置の事象があれば確定を保留する。

## 要件定義用の Skill

[requirements-engineering](../skills/requirements-engineering/SKILL.md) は要求の整理と要件定義書の作成・改訂に使う。
共通リポジトリにある Skill を明示して利用できる。各案件への導入や常時適用の設定は含まない。
作業前に [context.py](../skills/requirements-engineering/scripts/context.py) で対象タスクの作業範囲、成果物、依存関係、判定結果を取り出す。

```sh
uv run --python 3.11 --with-requirements process/requirements.txt python \
  skills/requirements-engineering/scripts/context.py --task R05 \
  --project process/examples/project.json --state process/examples/state.json --requirement REQ-02
```

`--task` を省くと要件定義タスクの一覧と工程完了判定を返す。
案件記録を指定しないときは判定結果が `null` になる。成果物の保存先は案件設定から取得し、本文と合意の根拠は Skill の利用時に確認する。

例えば「イベントの申込は1人2枠まで」なら、2枠申し込んで1枠を取り消した人がもう1枠申し込めるかで、上限の数え方を確認できる。
現行の規約に取消済みの枠を除くとあれば、その条項を根拠にする。扱いが決まっていなければ、上限の2枠は草案に残し、取消後の再申込の可否を未決事項とする。
こうした意味の確認は Skill が原文と資料を照合して行う。`canFinalize` は案件記録上の可否を示す。

## 成果物レビュー用の Skill

[deliverable-review](../skills/deliverable-review/SKILL.md) は、既存の成果物や差分を対象に、工程で決める範囲、他の成果物との整合、根拠、検証可能性を確認する。
レビューだけの依頼では成果物や判定記録を更新しない。2つの Skill の使い分けは [共通テンプレート](../templates/AGENTS.md.template) に記載している。

[context.py](../skills/deliverable-review/scripts/context.py) で、対象に関係する基準・参照元・利用先と、記録に基づく判定を取得できる。

```sh
uv run --python 3.11 --with-requirements process/requirements.txt python \
  skills/deliverable-review/scripts/context.py --deliverable DOC-02 --task R05 \
  --project process/examples/project.json --state process/examples/state.json --requirement REQ-02
```

| 指定 | 取得範囲 |
|---|---|
| 引数なし | 成果物と対応するタスクIDの一覧 |
| `--deliverable DOC-07` | 複数工程にわたる試験仕様・結果の基準と関連タスク |
| `--task T03` | 不具合対応で更新する両方の成果物と、着手・確定などの依存条件 |
| `--deliverable DOC-02 --task R05` | 要件定義書の機能要件に絞った基準と依存条件 |

案件設定と記録の指定は任意。記録がなければ `eligibility` は `null` になる。
スクリプトは成果物の本文を開かない。本文が読めなければレビューは保留になる。Skill は確認できた範囲で矛盾や欠落を指摘し、判断材料が不足する点は確認事項として分ける。

例の REQ-02 では、端末Aの強制終了後の復元は r3 の `state#/evidence/1` で判定不能となり、確定は保留になる。
草案に復元を目標として書いていれば、実現可否は確認事項になる。同じ記録を根拠に「復元に成功した」と書いていれば、本文と記録の食い違いを指摘できる。どちらの場合も、復元に失敗したかどうかはこの記録だけでは分からない。

修正案を出す際は、対応ごとに必要な前提を確認する。例えば T03 で修正版の合格を旧版の記録だけで裏付けている場合は、まずその根拠の誤りを指摘する。
対象ビルドで同じ条件の試験記録を確認できれば、実際の結果に合わせて本文と参照先を直す。実施状況が不明なら試験履歴を確認し、必要な試験が未実施と分かった場合に実施を提案する。

## 検証・判定処理のテスト

[検証テスト](tests/test_validate.py)、[判定テスト](tests/test_evaluate.py)、[要件定義 Skill のテスト](tests/test_requirements_skill.py)、[成果物レビュー Skill のテスト](tests/test_deliverable_review.py) をまとめて実行する。
判定テストには遠隔登録・方向共有・試験と提供の28ケースを含む。

```sh
uv run --python 3.11 --with-requirements process/requirements.txt python -m unittest discover -s process/tests
```

uv を使わない場合、Python 3.11 の仮想環境で `python -m pip install -r process/requirements.txt` を実行し、
上の各コマンドの `python` 以降を実行する。依存を準備した後はオフラインで検査できる。

### スキーマ単体のテスト

JSON Schema Draft 2020-12 を使う。`schemas/` の全ファイルを検証器に登録し、`$id` を使ってローカルで参照を解決する。
`.example` は識別用で、ダウンロード先ではない。分割した配列だけを確認する場合は、共通定義の `#/properties/tasks` などを入口にできる。

Node.js と Ajv 8 が利用できる環境では、リポジトリのルートで次を実行する。

```sh
node --test process/tests/schema.cjs
```

Ajv がない場合は、一時ディレクトリに検証用の依存だけを導入できる。

```sh
schema_tools=$(mktemp -d)
npm install --prefix "$schema_tools" --no-save --ignore-scripts --no-package-lock ajv@8.18.0
NODE_PATH="$schema_tools/node_modules" node --test process/tests/schema.cjs
```

スキーマ単体のテストでは必須項目、型、列挙値、条件の組み合わせ、完全に同じ要素の重複を検査する。

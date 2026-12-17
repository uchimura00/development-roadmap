# Development Roadmap

アプリ開発の成果物と進捗を表示する静的な依存関係図です。公開するのは、あらかじめ定義した成果物の名前と各ステータスの件数、取得時刻です。

[ロードマップ](https://uchimura00.github.io/development-roadmap/) · [カンバン](https://github.com/users/uchimura00/projects/5) · [更新履歴](https://github.com/uchimura00/development-roadmap/actions/workflows/pages.yml)

## 使い方

1. カンバンのカードで「工程」と「成果物」を選び、Status を変更する。下書きでも集計できる。
2. 進行中は金色、レビュー中は紫、着手可は青、完了は緑で表示する。成果物を選ぶと参照元と後続の作業を確認できる。関連カードへのリンクでカンバンを絞り込める。
3. 毎時13分と43分に GitHub Actions が集計して Pages を更新する。手動更新は Actions の Update roadmap から Run workflow を実行する。開いたページは5分ごとに最新の集計を取得する。

「成果物」を設定したアーカイブ外のカードが集計対象。工程の区分は public/map.json の成果物定義に従う。複数のカードがあれば、全件完了で完了、それ以外は進行中、レビュー中、着手可、未着手、状態未設定の順に表示する。未登録の枠は進捗率に含めない。図の線は参照関係の代表例で、着手を自動制限しない。

## 同期と検証

GitHub CLI で対象 Project の読み取りが可能な環境で以下を実行する。

```sh
python3 -m unittest discover -s tests
python3 scripts/export.py
python3 -m http.server --bind 127.0.0.1 --directory public 8276
```

Actions では PROJECT_READ_TOKEN をリポジトリの Actions Secret に設定する。読み取り権限が切れたときや集計が空になったときは前回の公開版を維持する。再発行時はシークレットを更新して手動実行する。タスク名・本文・担当者は取得しない。新しい成果物やステータスを追加する場合は scripts/export.py の選択肢IDと public/map.json および図の定義も確認する。

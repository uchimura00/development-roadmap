# Development Roadmap

アプリ開発の成果物と進捗を表示する静的な依存関係図です。公開するのは、あらかじめ定義した成果物の名前と各ステータスの件数、集計が変わった時刻です。

[ロードマップ](https://uchimura00.github.io/development-roadmap/) · [カンバン](https://github.com/users/uchimura00/projects/5) · [更新履歴](https://github.com/uchimura00/development-roadmap/actions/workflows/pages.yml)

## 使い方

1. カンバンのカードで「工程」と「成果物」を選び、Status を変更する。下書きでも集計できる。
2. 進行中は金色、レビュー中は紫、着手可は青、完了は緑で表示する。成果物を選ぶと参照元と後続の作業を確認できる。関連カードへのリンクでカンバンを絞り込める。
3. 連携元でのIssue・PRの操作時と毎時13分・43分に集計する。件数が変わると自動で Pages に反映される。開いたページは5分ごとに最新の集計を取得する。

「成果物」を設定したアーカイブ外のカードが集計対象。工程の区分は public/map.json の成果物定義に従う。複数のカードがあれば、全件完了で完了、それ以外は進行中、レビュー中、着手可、未着手、状態未設定の順に表示する。未登録の枠は進捗率に含めない。図の線は参照関係の代表例で、着手を自動制限しない。

## 同期と検証

公開用データの検証とローカル表示は以下の手順で実行する。

```sh
python3 -m unittest discover -s tests
python3 scripts/export.py
python3 -m http.server --bind 127.0.0.1 --directory public 8276
```

連携元が scripts/snapshot.json に成果物と状態別の件数、更新時刻だけを書き込む。公開側で Projects の権限は不要。Update roadmap はこの集計を再公開する。集計が空の場合や public/map.json にない成果物を含む場合は公開を中止する。

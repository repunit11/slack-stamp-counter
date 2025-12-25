# Slack Stamp Counter

Slack ワークスペースのスタンプ（リアクション）利用状況を集計し、CSV で出力する簡易 CLI です。指定した期間内に投稿されたメッセージに付いたリアクションの合計数を、スタンプ名ごとに集計します。

## 前提

- Python 3.9+
- 依存インストール: `pip install -r requirements.txt`（requests のみ）

## 必要な権限（Bot トークン想定）

- `conversations:read`
- `reactions:read`
- `channels:history`（パブリックのみ）

## 使い方

```bash
uv run main.py --token xoxb-...
```

出力ファイルは固定です。

- `reactions_branch.csv`
- `reactions_district.csv`
- `reactions_all.csv`

## 集計ロジック

1. `conversations.list` でパブリックチャンネルを列挙。
2. 各チャンネルに対し `conversations.history` を `oldest`/`latest` で期間絞りしてページング取得。
3. 各メッセージの `reactions` フィールドを集計し、スタンプ名ごとに合算。
4. 3種類の CSV を出力（降順でソート）。

## 固定設定

- 期間: `2025-01-01` 〜 `2025-12-31T23:59:59`
- チャンネル: 支部/地区/all の固定リスト（`main.py` に埋め込み）

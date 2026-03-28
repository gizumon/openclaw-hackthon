---
name: voice-call
description: Use this skill when the user asks OpenClaw to "make a phone call", "call someone", "start a voice conversation", "電話をかけて", "音声通話を開始", or when orchestrating AI voice conversations over phone. Handles the full pipeline: Twilio outbound call → Gemini STT → OpenClaw LLM → Gemini TTS → Twilio playback.
version: 1.0.0
tools: Read, Bash, Glob, Grep
---

# Voice Call Skill

OpenClawが電話越しにリアルタイム音声会話を行うためのスキル。\
**Twilio（電話） → Gemini STT（音声→テキスト） → Claude LLM（返答生成） → Gemini TTS（テキスト→音声）** のパイプラインを制御する。

---

## Phase 1 — 通話前の確認

ユーザーから電話発信を依頼されたら、まずデモモードを確認する。

### デモモード確認

```bash
curl -s http://localhost:8000/health | python3 -c "import sys,json; print(json.load(sys.stdin))"
```

サーバーの `.env` に `DEMO_PHONE_NUMBER` が設定されている場合は**デモモード**。
- 電話番号はサーバー側で固定されるため、ユーザーへの確認不要
- 発信リクエストの `to` フィールドは任意の値でよい（サーバーが上書きする）

### 通常モード（DEMO_PHONE_NUMBER 未設定）の確認事項

| 項目 | 確認内容 |
|------|---------|
| **電話番号** | 発信先（E.164形式 例: +819012345678） |
| **会話の目的** | AIが何を話すか（アポ確認、調査、通知 等） |
| **システムプロンプト** | AIのキャラクター・役割・制約 |
| **終了条件** | いつ通話を終えるか（目的達成、相手が切る 等） |

情報が揃っていれば確認をスキップして Phase 2 へ進む。

---

## Phase 2 — サーバー起動確認

通話を開始する前に、バックエンドサーバーが起動しているか確認する。

```bash
# サーバーのヘルスチェック
curl -s http://localhost:8000/health
```

- **起動済み**: Phase 3 へ進む
- **未起動**: ユーザーに起動を依頼する

```bash
# サーバー起動コマンド（未起動の場合にユーザーへ案内）
cd server && uvicorn main:app --host 0.0.0.0 --port 8000
```

---

## Phase 3 — 通話の発信

Twilio API を通じて発信する。

### 発信リクエスト

```bash
# Twilio経由で発信
curl -s -X POST http://localhost:8000/calls \
  -H "Content-Type: application/json" \
  -d '{
    "to": "<発信先電話番号>",
    "system_prompt": "<AIの役割・目的>",
    "end_condition": "<終了条件>"
  }'
```

レスポンスの `call_sid` を記録する。これが通話セッションの識別子。

---

## Phase 4 — 通話中のモニタリング

通話中は状態をポーリングしてユーザーに進捗を伝える。

```bash
# 通話ステータス確認
curl -s http://localhost:8000/calls/<call_sid>/status
```

### ステータスの解釈

| status | 意味 | アクション |
|--------|------|-----------|
| `queued` | 発信待ち | 待機 |
| `ringing` | 呼び出し中 | 待機 |
| `in-progress` | 通話中 | 会話ログを表示 |
| `completed` | 通話終了 | Phase 5 へ |
| `failed` / `busy` / `no-answer` | 失敗 | エラーハンドリング |

---

## Phase 5 — 通話後の結果報告

通話終了後、会話ログと結果をユーザーに報告する。

```bash
# 会話ログの取得
curl -s http://localhost:8000/calls/<call_sid>/transcript
```

報告内容:
1. 通話の要約（誰が何を言ったか）
2. 目的の達成可否
3. 次のアクション（必要であれば）

---

## エラーハンドリング

| エラー | 対処 |
|--------|------|
| サーバー未起動 | 起動コマンドをユーザーに案内 |
| 発信失敗（busy/no-answer） | リトライするか確認 |
| Gemini STT エラー | ログを確認し、API キーを検証 |
| Gemini TTS エラー | ログを確認し、API キーを検証 |
| Twilio 認証エラー | 環境変数 `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` を確認 |

---

## 参考情報

- パイプライン詳細: `references/pipeline.md`
- 音声フォーマット変換: `references/audio-format.md`
- API設定: `docs/voice-conversation-design.md`

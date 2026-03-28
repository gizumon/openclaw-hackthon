# OpenClaw 音声会話システム 設計書

> **信頼性ポリシー**: 本設計は各サービスの公式ドキュメントに基づく。未検証の仕様には ⚠️ マークを付記。

---

## 1. システム概要

AIが電話越しにリアルタイム音声会話を行うシステム。

```
ユーザー → OpenClaw → Twilio API → 電話発信
                           ↓
相手の声 → Twilio Media Streams → STT(Gemini API) → テキスト化
                           ↓
テキスト → OpenClaw LLM → 返答生成 → TTS(Gemini TTS) → 音声化
                           ↓
                    Twilio → 相手に音声送信
```

---

## 2. コンポーネント構成

### 2.1 Twilio（電話基盤）
- **役割**: 電話の発着信、音声ストリームの送受信
- **仕様根拠**: [Twilio Media Streams 公式ドキュメント](https://www.twilio.com/docs/voice/media-streams)
- **音声フォーマット**: mulaw（μ-law）、8kHz、モノラル（公式確認済み）
- **接続方式**: WebSocket（サーバー側でエンドポイントを用意する必要あり）
- **TwiML**: `<Stream>` タグで Media Stream を開始する

```xml
<!-- TwiML設定例 -->
<Response>
  <Connect>
    <Stream url="wss://your-server.com/media-stream"/>
  </Connect>
</Response>
```

### 2.2 STT: Gemini API Audio（音声→テキスト）
- **役割**: Twilio から受け取った音声をリアルタイムでテキスト化
- **仕様根拠**: [Gemini API Audio 公式ドキュメント](https://ai.google.dev/gemini-api/docs/audio?hl=ja)
- **接続方式**: Gemini Live API WebSocket
  ```
  wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key=YOUR_API_KEY
  ```
- **入力フォーマット**: PCM16、16kHz、リトルエンディアン（`audio/pcm;rate=16000`）
- **⚠️ 音声変換が必要**: Twilio の mulaw 8kHz → PCM16 16kHz に変換してから送信
  - mulaw デコード: Python `audioop.ulaw2lin()`
  - リサンプリング 8kHz → 16kHz: `audioop.ratecv()` または `soxr`
- **推奨モデル**: `gemini-2.0-flash`（Live API 対応、⚠️ 正確なモデルIDは公式で要確認）
- **日本語サポート**: 対応済み（GA）

### 2.3 LLM: OpenClaw（テキスト→返答テキスト）
- **役割**: ユーザーの発話テキストを処理し、返答を生成
- **接続方式**: Claude API（Streaming）
- **仕様根拠**: [Anthropic Claude API 公式ドキュメント](https://docs.anthropic.com/en/api/)
- **推奨モデル**: `claude-sonnet-4-6`（速度と品質のバランス）
- **実装要件**:
  - ストリーミングレスポンス（`stream=True`）で文章単位に分割して TTS に送る
  - 会話履歴（`messages` 配列）を保持して多ターン会話を実現
  - 1ターンあたりの目標レイテンシ: **500ms 以下**

### 2.4 TTS: Gemini TTS（テキスト→音声）
- **役割**: LLM の返答テキストを音声に変換
- **仕様根拠**: [Google Cloud Gemini TTS 公式ドキュメント](https://docs.cloud.google.com/text-to-speech/docs/gemini-tts?hl=ja)
- **接続方式**: Cloud Text-to-Speech API または Vertex AI API
  ```
  POST https://texttospeech.googleapis.com/v1/text:synthesize
  ```
- **推奨モデル**: `gemini-2.5-flash-tts`（低遅延・コスト効率）
- **出力フォーマット**: MULAW（ストリーミング出力で対応済み）
  - **⚠️ サンプルレートの変換が必要**: Gemini TTS 出力は 24kHz → Twilio の 8kHz にダウンサンプリング
- **日本語サポート**: 対応済み（GA、`ja-JP`）
- **レート制限**: 150 クエリ/分

---

## 3. 音声フォーマット変換フロー

Twilio と Gemini API のフォーマットが異なるため、変換処理が必要。

```
[受信側: Twilio → Gemini STT]
  mulaw 8kHz
    → audioop.ulaw2lin()  ← mulaw を 16bit PCM にデコード
    → audioop.ratecv()    ← 8kHz → 16kHz にリサンプリング
    → Gemini Live API へ送信（audio/pcm;rate=16000）

[送信側: Gemini TTS → Twilio]
  Gemini TTS 出力（MULAW 24kHz）
    → audioop.ratecv()    ← 24kHz → 8kHz にダウンサンプリング
    → Base64エンコード
    → Twilio WebSocket へ送信
```

---

## 4. データフロー詳細

```
[Twilio WebSocket]
  → Base64デコード + mulaw 8kHz 音声チャンク
  → PCM16 16kHz に変換
  → [Gemini Live API WebSocket] 送信
  → transcript 受信（確定テキスト）
  → [Claude API] ストリーミング送信（会話履歴付き）
  → テキストチャンク受信（句読点・文末で区切る）
  → [Gemini TTS API] 送信
  → MULAW音声受信
  → 24kHz → 8kHz ダウンサンプリング
  → Base64エンコード
  → [Twilio WebSocket] media メッセージで送信
```

---

## 5. サーバーアーキテクチャ

### 5.1 技術スタック（推奨）
- **言語**: Python 3.11+（非同期処理に `asyncio` + `websockets`）
- **Webフレームワーク**: FastAPI（WebSocket サポートが充実）
- **音声変換**: `audioop`（標準ライブラリ）または `soxr`

### 5.2 エンドポイント構成
```
POST /incoming-call     ← Twilio Webhook（TwiML返却）
WS   /media-stream      ← Twilio Media Streams WebSocket
GET  /health            ← ヘルスチェック
```

### 5.3 会話状態管理
```python
# 疑似コード（不変パターンで管理）
@dataclass(frozen=True)
class ConversationState:
    call_sid: str
    messages: tuple[Message, ...]  # 不変タプル
    is_speaking: bool

def add_message(state: ConversationState, message: Message) -> ConversationState:
    return ConversationState(
        call_sid=state.call_sid,
        messages=state.messages + (message,),
        is_speaking=state.is_speaking,
    )
```

---

## 6. レイテンシ最適化戦略

| 区間 | 目標 | 対策 |
|------|------|------|
| Twilio → Gemini STT | < 150ms | 軽量な audioop 変換のみ |
| Gemini STT → テキスト確定 | < 400ms | Live API のストリーミング利用 |
| テキスト → LLM 初回トークン | < 300ms | Claude Streaming |
| LLM → TTS 初回音声 | < 200ms | 文節単位で TTS に送信 |
| TTS → Twilio 送信 | < 150ms | ストリーミング出力を直接転送 |
| **合計目標** | **< 1200ms** | |

### 割り込み処理（Barge-in）
- ユーザーが話し始めたら AI の発話を停止する
- Gemini Live API の interim transcript で検出し、TTS リクエストをキャンセル

---

## 7. エラーハンドリング

```
WebSocket切断             → 通話を適切に終了、リソースを解放
Gemini STT タイムアウト   → 再接続ロジック（指数バックオフ）
LLM エラー                → フォールバック返答（「少々お待ちください」）
Gemini TTS エラー         → 再試行（最大3回）
Twilio 切断               → セッション状態をクリーンアップ
```

---

## 8. 実装ファイル構成（提案）

```
openclaw/
├── server/
│   ├── main.py              # FastAPI エントリーポイント
│   ├── call_handler.py      # Twilio Webhook / TwiML 生成
│   ├── media_stream.py      # Twilio WebSocket ハンドラー
│   ├── audio/
│   │   └── converter.py     # mulaw ↔ PCM16 変換・リサンプリング
│   ├── stt/
│   │   └── gemini_stt.py    # Gemini Live API STT クライアント
│   ├── llm/
│   │   └── claude.py        # Claude API クライアント
│   ├── tts/
│   │   └── gemini_tts.py    # Gemini TTS クライアント
│   ├── models/
│   │   └── conversation.py  # 不変データモデル
│   └── config.py            # 設定（環境変数）
├── .env.example
└── requirements.txt
```

---

## 9. 必要な環境変数

```bash
TWILIO_ACCOUNT_SID=...
TWILIO_AUTH_TOKEN=...
GOOGLE_API_KEY=...           # Gemini STT (Live API) 用
GOOGLE_CLOUD_PROJECT_ID=...  # Gemini TTS (Cloud TTS API) 用
ANTHROPIC_API_KEY=...
SERVER_URL=wss://your-server.com  # Twilio から到達可能な公開URL
```

---

## 10. 必要なアカウント

| サービス | 用途 | 取得が必要なもの |
|---------|------|----------------|
| **Twilio** | 電話発着信・Media Streams | Account SID, Auth Token, 電話番号 |
| **Google Cloud** | Gemini STT + Gemini TTS | API Key（Gemini）, Project ID（Cloud TTS） |
| **Anthropic** | LLM（返答生成） | API Key |

---

## 11. ⚠️ 未検証・要確認事項

| 項目 | 確認方法 |
|------|----------|
| Gemini Live API の正確なモデルID | [公式モデル一覧](https://ai.google.dev/gemini-api/docs/models) で確認 |
| Gemini TTS MULAW出力の 8kHz サポート | API テストで出力サンプルレートを実測 |
| Gemini Live API の日本語 STT 精度 | テスト音声で精度測定 |
| audioop による変換のレイテンシ影響 | プロファイリングで計測 |
| 複数同時接続時のスケーラビリティ | ロードテスト |

---

*設計書バージョン: 1.1 / 更新日: 2026-03-28*

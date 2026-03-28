# 音声会話パイプライン リファレンス

## データフロー

```
[発信]
OpenClaw → POST /calls → Twilio API → 電話発信

[音声受信・STT]
相手の声
  → Twilio Media Streams (WebSocket)
  → mulaw 8kHz
  → audioop: mulaw → PCM16、8kHz → 16kHz
  → Gemini Live API (audio/pcm;rate=16000)
  → テキスト確定

[LLM推論]
テキスト + 会話履歴
  → Claude API (claude-sonnet-4-6, streaming)
  → 返答テキスト（文節単位でストリーミング）

[TTS・送信]
返答テキスト
  → Gemini TTS API (gemini-2.5-flash-tts, MULAW出力)
  → audioop: 24kHz → 8kHz ダウンサンプリング
  → Twilio WebSocket → 相手に再生
```

## 音声フォーマット変換

| 区間 | フォーマット | 変換処理 |
|------|------------|---------|
| Twilio 受信 | mulaw 8kHz | — |
| Gemini STT 入力 | PCM16 16kHz | `audioop.ulaw2lin()` + `audioop.ratecv()` |
| Gemini TTS 出力 | MULAW 24kHz | — |
| Twilio 送信 | mulaw 8kHz | `audioop.ratecv()` (24k→8k) |

## 主要APIエンドポイント

| API | エンドポイント | 仕様根拠 |
|-----|--------------|---------|
| Gemini STT (Live) | `wss://generativelanguage.googleapis.com/ws/...` | [公式](https://ai.google.dev/gemini-api/docs/audio?hl=ja) |
| Gemini TTS | `POST https://texttospeech.googleapis.com/v1/text:synthesize` | [公式](https://docs.cloud.google.com/text-to-speech/docs/gemini-tts?hl=ja) |
| Twilio Media Streams | `wss://<your-server>/media-stream` | [公式](https://www.twilio.com/docs/voice/media-streams) |

## レイテンシ目標

| 区間 | 目標 |
|------|------|
| Twilio → Gemini STT テキスト確定 | < 550ms |
| テキスト → Claude 初回トークン | < 300ms |
| Claude → Gemini TTS 初回音声 | < 200ms |
| **1ターン合計** | **< 1200ms** |

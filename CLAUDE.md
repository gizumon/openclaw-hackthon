# OpenClaw Hackathon - Skills Repository

## プロジェクト概要

LINEに連携したOpenClawエージェントが、タクシー会社に音声通話して予約を代行するサービス。
このリポジトリではOpenClaw向けの**スキル（SKILL.md）**を作成・管理する。

## OpenClaw とは

ローカルで動作するオープンソースのAIエージェントプラットフォーム。LINE、WhatsApp等22+のメッセージングサービスと連携できる。

- **公式ドキュメント**: https://docs.openclaw.ai
- **スキルマーケット (ClawHub)**: https://clawhub.com
- **Gateway**: デフォルト `localhost:18789` で動作

### LINE連携の仕組み

```
ユーザー → LINE Official Account → Webhook → OpenClaw Gateway → スキル実行 → LINE返信
```

## SKILL.md ファイル形式

スキルは `<skill-name>/SKILL.md` として配置する。

```
skills/
└── <skill-name>/
    ├── SKILL.md        # 必須: メインファイル
    ├── scripts/        # 実行スクリプト（決定論的処理向け）
    └── references/     # 参照ドキュメント
```

### フロントマター（必須）

```yaml
---
name: skill-identifier
description: |
  スキルの説明。いつ使うかを明確に書く。
  これがトリガー判定に使われる最重要フィールド。
version: 1.0.0
---
```

### フロントマター（任意）

```yaml
metadata:
  openclaw:
    requires:
      env: [API_KEY]       # 必要な環境変数
      bins: [curl]         # 必要なCLIツール
    primaryEnv: API_KEY    # 主要な認証変数
emoji: 📞
```

### ボディ（Markdownで記述）

エージェントがランタイムに従う自然言語の指示を書く。

```markdown
## 概要
## 手順
## 制約・ルール
## 例
```

**重要**: `description` が最も重要。スキル選択時に常にコンテキストに入り、トリガー判定に使われる。

## 音声通話スキルのアーキテクチャ

```
OpenClaw → Twilio API（電話発信）
               ↓
相手の声 → Twilio Media Streams → Gemini Live API（STT）→ テキスト化
               ↓
テキスト → Claude API（返答生成）→ Gemini TTS（音声化）→ Twilio → 相手に送信
```

詳細設計: [`docs/voice-conversation-design.md`](docs/voice-conversation-design.md)

## 必要な環境変数

```bash
TWILIO_ACCOUNT_SID=...
TWILIO_AUTH_TOKEN=...
GOOGLE_API_KEY=...
GOOGLE_CLOUD_PROJECT_ID=...
ANTHROPIC_API_KEY=...
SERVER_URL=wss://your-server.com
```

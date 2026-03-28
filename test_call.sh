#!/usr/bin/env bash
# test_call.sh — OpenClaw Voice Server の API をテストするシェルスクリプト
#
# 使い方:
#   ./test_call.sh                     # .env から発信先を読み込んで実行
#   ./test_call.sh +819012345678       # 発信先を上書き指定
#   POLL_MAX=20 ./test_call.sh         # ポーリング回数を変更
#
# 前提: サーバーが起動済み (uvicorn main:app --host 0.0.0.0 --port 8000)

set -euo pipefail

# ── .env 読み込み ─────────────────────────────────────────────────────────────
ENV_FILE="$(dirname "$0")/.env"
if [[ -f "${ENV_FILE}" ]]; then
  # export しつつ読み込む（コメント行・空行はスキップ）
  set -a
  # shellcheck disable=SC1090
  source <(grep -E '^\s*[A-Za-z_][A-Za-z0-9_]*=' "${ENV_FILE}" | sed 's/^[[:space:]]*//')
  set +a
fi

# ── 設定 ──────────────────────────────────────────────────────────────────────
BASE_URL="${BASE_URL:-http://localhost:8000}"
# 引数 > DEMO_PHONE_NUMBER > デフォルト値 の優先順位
TO="${1:-${DEMO_PHONE_NUMBER:-+819000000000}}"
POLL_INTERVAL="${POLL_INTERVAL:-3}"      # ステータス確認間隔（秒）
POLL_MAX="${POLL_MAX:-30}"              # 最大ポーリング回数（合計 90 秒）

SYSTEM_PROMPT="あなたはタクシーを予約するAIアシスタントです。
乗車場所: 東京駅
乗車人数: 2名
日本語で簡潔に話し、予約が完了したら通話を終えてください。"

# ── カラー出力 ────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
ok()   { echo -e "${GREEN}  ✓ $*${NC}"; }
fail() { echo -e "${RED}  ✗ $*${NC}"; exit 1; }
info() { echo -e "${CYAN}  → $*${NC}"; }
warn() { echo -e "${YELLOW}  ! $*${NC}"; }

echo "========================================"
echo "  OpenClaw Voice Server — API テスト"
echo "========================================"
echo ""

# ── 1. ヘルスチェック ─────────────────────────────────────────────────────────
echo "── 1. ヘルスチェック ──"
HEALTH=$(curl -sf "${BASE_URL}/health" 2>&1) || fail "サーバーに接続できません: ${BASE_URL}"
info "レスポンス: ${HEALTH}"
ok "サーバー起動確認"
echo ""

# ── 2. 通話発信 ───────────────────────────────────────────────────────────────
echo "── 2. 通話発信 ──"
info "発信先: ${TO}"

CALL_RESP=$(curl -sf -X POST "${BASE_URL}/calls" \
  -H "Content-Type: application/json" \
  -d "{
    \"to\": \"${TO}\",
    \"system_prompt\": $(echo "${SYSTEM_PROMPT}" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))'),
    \"end_condition\": \"予約が完了するか、相手が電話を切った時点\"
  }") || fail "通話発信リクエストに失敗しました"

info "レスポンス: ${CALL_RESP}"

CALL_SID=$(echo "${CALL_RESP}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["call_sid"])')
DEMO=$(echo "${CALL_RESP}"     | python3 -c 'import json,sys; print(json.load(sys.stdin).get("demo", False))')
ACTUAL_TO=$(echo "${CALL_RESP}"| python3 -c 'import json,sys; print(json.load(sys.stdin).get("to", ""))')

info "call_sid: ${CALL_SID}"
[[ "${DEMO}" == "True" ]] && warn "デモモード: 実際の発信先は ${ACTUAL_TO}"
ok "通話発信リクエスト成功"
echo ""

# ── 3. ステータスポーリング ───────────────────────────────────────────────────
echo "── 3. ステータスモニタリング ──"
info "最大 $((POLL_MAX * POLL_INTERVAL)) 秒間ポーリングします"

FINAL_STATUS=""
for i in $(seq 1 "${POLL_MAX}"); do
  sleep "${POLL_INTERVAL}"
  STATUS_RESP=$(curl -sf "${BASE_URL}/calls/${CALL_SID}/status" 2>/dev/null) || {
    warn "ステータス取得失敗 (${i}/${POLL_MAX})"
    continue
  }
  STATUS=$(echo "${STATUS_RESP}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')
  echo -e "  [${i}/${POLL_MAX}] ${STATUS}"

  case "${STATUS}" in
    completed)        FINAL_STATUS="completed"; break ;;
    failed|busy|no-answer) FINAL_STATUS="${STATUS}"; break ;;
  esac
done

if [[ -z "${FINAL_STATUS}" ]]; then
  warn "タイムアウト: ポーリング上限に達しました (最終ステータス: ${STATUS})"
  FINAL_STATUS="${STATUS}"
fi

echo ""

# ── 4. 会話ログ取得 ───────────────────────────────────────────────────────────
echo "── 4. 会話ログ ──"
TRANSCRIPT_RESP=$(curl -sf "${BASE_URL}/calls/${CALL_SID}/transcript" 2>/dev/null) || {
  warn "会話ログの取得に失敗しました"
  TRANSCRIPT_RESP='{"messages":[]}'
}

MSG_COUNT=$(echo "${TRANSCRIPT_RESP}" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["messages"]))')
info "メッセージ数: ${MSG_COUNT}"

if [[ "${MSG_COUNT}" -gt 0 ]]; then
  echo "${TRANSCRIPT_RESP}" | python3 -c '
import json, sys
data = json.load(sys.stdin)
for m in data["messages"]:
    role = m.get("role", "?")
    text = m.get("content", m.get("text", ""))
    print(f"  [{role}] {text}")
'
fi
echo ""

# ── 結果サマリー ─────────────────────────────────────────────────────────────
echo "========================================"
echo "  結果サマリー"
echo "========================================"
case "${FINAL_STATUS}" in
  completed) ok "通話完了 (${FINAL_STATUS})" ;;
  failed|busy|no-answer) fail "通話失敗: ${FINAL_STATUS}" ;;
  *) warn "終了ステータス不明: ${FINAL_STATUS}" ;;
esac

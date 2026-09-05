#!/usr/bin/env bash
# Log generator — Bash Script required by the data-flow scenario.
# Emits:  myfirsylog : $timestamp hello devops {json}
# and sends it to the local rsyslog TCP port.
set -euo pipefail

HOST="${RSYSLOG_HOST:-rsyslog}"
PORT="${RSYSLOG_PORT:-5140}"
INTERVAL="${LOG_INTERVAL_SEC:-3}"

emit_one() {
  local ts population men divisor women hOffset vOffset sun0 sun1 payload line
  ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  population="$(shuf -i 1000000-15000000 -n 1)"
  men="$(awk -v p="$population" 'BEGIN { srand(); printf "%d", int(p * (0.48 + rand() * 0.04)) }')"
  divisor="$(shuf -i 2-9 -n 1)"
  women=$((population / divisor))
  hOffset=$((2 * population))
  vOffset=100
  sun0="$(awk 'BEGIN { srand(); printf "%.2f", 60 + rand() * 40 }')"
  sun1="$(awk -v s="$sun0" 'BEGIN { printf "%.2f", (s / 100) * 90 }')"
  payload=$(printf '{"iran":{"city":"tehran","population":%s,"men":%s,"women":%s,"hOffset":%s,"vOffset":%s,"weather":"sun1.city = (sun1.city / 100) * 90; result=%s","sun1_city_before":%s,"sun1_city_after":%s,"women_divisor":%s}}' \
    "$population" "$men" "$women" "$hOffset" "$vOffset" "$sun1" "$sun0" "$sun1" "$divisor")
  line="myfirsylog : ${ts} hello devops ${payload}"
  printf '%s\n' "$line"
}

send_line() {
  local line="$1"
  if (echo >/dev/tcp/"$HOST"/"$PORT") >/dev/null 2>&1; then
    printf '%s\n' "$line" >/dev/tcp/"$HOST"/"$PORT"
    return 0
  fi
  if command -v nc >/dev/null 2>&1; then
    printf '%s\n' "$line" | nc -w 2 "$HOST" "$PORT"
    return 0
  fi
  echo "cannot reach ${HOST}:${PORT}" >&2
  return 1
}

if [[ "${1:-}" == "--once" ]]; then
  emit_one
  exit 0
fi

echo "[generator] sending myfirsylog to ${HOST}:${PORT} every ${INTERVAL}s"
while true; do
  line="$(emit_one)"
  if send_line "$line"; then
    echo "[generator] sent $(echo "$line" | cut -c1-80)..."
  else
    echo "[generator] retry in ${INTERVAL}s" >&2
  fi
  sleep "$INTERVAL"
done

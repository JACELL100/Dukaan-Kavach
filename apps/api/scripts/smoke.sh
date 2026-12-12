#!/usr/bin/env bash
# Curl every endpoint against a running API started with DEV_AUTH=1.
#   bash scripts/smoke.sh [base_url] [replay_date] [ward]
# Needs: curl, python (for JSON field extraction). CRON_SECRET is read from env if set.
set -u
B=${1:-http://localhost:8000}
RD=${2:-}
W=${3:-L}
M=(-H "X-Dev-User: merchant")
O=(-H "X-Dev-User: ops")
J=(-H "Content-Type: application/json")
C=(-H "X-Cron-Secret: ${CRON_SECRET:-}")
fail=0
j() { python -c "import sys,json; d=json.load(sys.stdin); print(eval(sys.argv[1]))" "$1"; }
hit() {  # name expected_status curl-args...
  local name=$1 exp=$2; shift 2
  local out code
  out=$(curl -s -w '\n%{http_code}' "$@")
  code=${out##*$'\n'}
  body=${out%$'\n'*}
  if [[ "$code" == "$exp" ]]; then echo "OK   $code $name  $(echo "$body" | head -c 160 | tr '\n' ' ')";
  else echo "FAIL $code (want $exp) $name  $(echo "$body" | head -c 300)"; fail=1; fi
}

hit health 200 $B/health
hit public-stats 200 $B/v1/public/stats
hit demo-merchants 200 $B/v1/public/demo-merchants
hit me-unauth 401 $B/v1/me
hit me 200 "${M[@]}" $B/v1/me
hit claim-demo 200 -X POST "${M[@]}" "${J[@]}" -d '{}' $B/v1/merchants/claim-demo
MID=$(curl -s "${M[@]}" $B/v1/me | j 'd["merchant"]["id"]')
hit merchants-ops 200 "${O[@]}" "$B/v1/merchants?ward_code=L&limit=3"
hit merchants-forbidden 403 "${M[@]}" $B/v1/merchants
hit pulse 200 "${M[@]}" $B/v1/merchants/$MID/pulse
hit history 200 "${M[@]}" "$B/v1/merchants/$MID/history?days=30"
QID=$(curl -s -X POST "${M[@]}" "${J[@]}" -d '{}' $B/v1/quotes | j 'd["id"]')
hit quote 200 -X POST "${M[@]}" "${J[@]}" -d '{}' $B/v1/quotes
hit policy-no-consent 422 -X POST "${M[@]}" "${J[@]}" -d "{\"quote_id\":\"$QID\"}" $B/v1/policies
KEY=smoke-$RANDOM
hit policy 201 -X POST "${M[@]}" "${J[@]}" -H "Idempotency-Key: $KEY" -d "{\"quote_id\":\"$QID\",\"consent\":true,\"emi_first\":true}" $B/v1/policies
P1=$(curl -s -X POST "${M[@]}" "${J[@]}" -H "Idempotency-Key: $KEY" -d "{\"quote_id\":\"$QID\",\"consent\":true}" $B/v1/policies | j 'd["id"]')
P2=$(curl -s -X POST "${M[@]}" "${J[@]}" -H "Idempotency-Key: $KEY" -d "{\"quote_id\":\"$QID\",\"consent\":true}" $B/v1/policies | j 'd["id"]')
[[ "$P1" == "$P2" ]] && echo "OK   idempotent policy ($P1)" || { echo "FAIL idempotency $P1 != $P2"; fail=1; }
hit policy-get 200 "${M[@]}" $B/v1/policies/$P1
hit policies-list 200 "${M[@]}" $B/v1/policies
hit payouts 200 "${M[@]}" "$B/v1/payouts?merchant_id=$MID"
hit loans 200 "${M[@]}" "$B/v1/loans?merchant_id=$MID"
hit weather 200 "${M[@]}" $B/v1/weather/L
hit assistant-chat 200 -X POST "${M[@]}" "${J[@]}" -d '{"message":"Baarish mein paisa kab milega?"}' $B/v1/assistant/chat
if [[ -n "${SMOKE_AUDIO:-}" ]]; then
  hit assistant-voice 200 -X POST "${M[@]}" -F "audio=@${SMOKE_AUDIO}" $B/v1/assistant/voice
fi
hit kpis 200 "${O[@]}" $B/v1/ops/kpis
hit kpis-forbidden 403 "${M[@]}" $B/v1/ops/kpis
hit map 200 "${O[@]}" $B/v1/ops/map
hit events 200 "${O[@]}" "$B/v1/events?limit=5"
hit events-review-queue 200 "${O[@]}" "$B/v1/events?status=review"
hit settings 200 "${O[@]}" $B/v1/ops/settings
hit settings-post 200 -X POST "${O[@]}" "${J[@]}" -d '{"trigger_mode":"weather_only"}' $B/v1/ops/settings
hit backtest 200 "${O[@]}" $B/v1/ops/backtest
hit lender-sim 200 "${O[@]}" $B/v1/ops/lender-sim
hit replay-days 200 "${O[@]}" "$B/v1/ops/replay/days?ward_code=$W"
[[ -z "$RD" ]] && RD=$(curl -s "${O[@]}" "$B/v1/ops/replay/days?ward_code=$W" | j 'd["items"][0]["date"]')
hit replay-start 200 -X POST "${O[@]}" "${J[@]}" -d "{\"date\":\"$RD\",\"ward_code\":\"$W\",\"speed\":72000}" $B/v1/ops/replay
echo "---- replay stream $RD $W"
curl -sN "$B/v1/ops/replay/stream?date=$RD&ward_code=$W&speed=72000&dev_user=ops" | grep '^event:' | sort | uniq -c
TID=$(curl -s "${O[@]}" "$B/v1/triggers?ward_code=$W&fired=true&limit=1" | j 'd["items"][0]["id"]')
hit triggers 200 "${O[@]}" "$B/v1/triggers?limit=3"
hit trigger-get 200 "${O[@]}" $B/v1/triggers/$TID
EID=$(curl -s "${O[@]}" "$B/v1/events?limit=1" | j 'd["items"][0]["id"]')
hit event-review 200 -X POST "${O[@]}" "${J[@]}" -d '{"action":"confirm","note":"smoke"}' $B/v1/events/$EID/review
PAY=$(curl -s "${M[@]}" "$B/v1/payouts?merchant_id=$MID" | j 'd["items"][0]["id"] if d["items"] else ""')
hit proof-policy 200 $B/v1/proof/policy/$P1
hit proof-trigger 200 $B/v1/proof/trigger/$TID
[[ -n "$PAY" ]] && hit proof-payout 200 $B/v1/proof/payout/$PAY
curl -s $B/v1/proof/policy/$P1 | j '"proof match=" + str(d["match"])'
hit fraud-flags 200 "${O[@]}" $B/v1/ops/fraud-flags
hit job-no-secret 401 -X POST -H "X-Cron-Secret: wrong" $B/jobs/tick-sales
hit job-ingest-weather 200 -X POST "${C[@]}" $B/jobs/ingest-weather
hit job-tick-sales 200 -X POST "${C[@]}" $B/jobs/tick-sales
hit job-run-triggers 200 -X POST "${C[@]}" $B/jobs/run-triggers
hit job-chain-retry 200 -X POST "${C[@]}" $B/jobs/chain-retry
if [[ -z "${SMOKE_SKIP_SLOW:-}" ]]; then
  hit job-ingest-news 200 -X POST "${C[@]}" $B/jobs/ingest-news
  hit job-daily 200 -X POST "${C[@]}" $B/jobs/daily
fi
exit $fail

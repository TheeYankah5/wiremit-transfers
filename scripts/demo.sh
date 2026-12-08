#!/bin/bash
# A walk through the running service. Press Enter to move to the next step.  make demo
set -u
cd "$(dirname "$0")/.."
PORT=$(grep -s '^WEB_PORT=' .env | cut -d= -f2)
API="http://localhost:${PORT:-8088}"

step() { [ -t 0 ] && [ "${STARTED:-}" ] && read -r -p $'\n[Enter] '; STARTED=1; printf '\n\033[1;32m%s\033[0m\n' "$1"; }
call() { printf '\033[2m$ curl -X %s %s %s\033[0m\n' "$1" "$2" "${3:-}"
         curl -s -X "$1" "$API$2" -H 'Content-Type: application/json' ${3:+-d "$3"} -w '\n-> HTTP %{http_code}\n'; }

step "1. Is it healthy?"
call GET /health

step "2. Create a transfer: USD 100, so the fee is 3.00"
REPLY_BODY=$(call POST /transfers '{"customerId":1,"recipientId":1,"amount":100}'); echo "$REPLY_BODY"
ID=$(echo "$REPLY_BODY" | sed -n 's/.*"id":\([0-9]*\).*/\1/p')

step "3. Invalid: USD 5 is below the minimum"
call POST /transfers '{"customerId":1,"recipientId":1,"amount":5}'

step "4. Invalid: recipient 3 belongs to somebody else"
call POST /transfers '{"customerId":1,"recipientId":3,"amount":100}'

step "5. Cancel the transfer from step 2"
call PATCH "/transfers/$ID/cancel"

step "6. Cancel it again: refused, it is no longer PENDING"
call PATCH "/transfers/$ID/cancel"

step "7. Customer 1's PENDING transfers, newest first"
call GET "/customers/1/transfers?status=PENDING"

step "8. The three queries"
make -s queries

step "9. Rate limit: 15 more in a row (10 a minute are allowed, counting the ones above)"
for _ in $(seq 15); do
    curl -s -o /dev/null -w '%{http_code} ' -X POST "$API/transfers" -H 'Content-Type: application/json' -d '{"customerId":1,"recipientId":1,"amount":1}'
done
printf '\n\nThe refusal:\n'
curl -si -X POST "$API/transfers" -H 'Content-Type: application/json' -d '{"customerId":1,"recipientId":1,"amount":1}' | grep -iE '^HTTP|^retry-after|^x-ratelimit|^\{'
echo

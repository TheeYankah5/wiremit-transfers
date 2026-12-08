#!/bin/sh
# Runs once, after the .sql files, when the database volume is empty.
# Each service gets its own login that can do only what that service needs. If the API were ever broken into, its
# login still could not delete a transfer, change an amount or read staff passwords.
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v db="$POSTGRES_DB" -v api_pw="$API_DB_PASSWORD" -v bo_pw="$BACKOFFICE_DB_PASSWORD" -v wallet_pw="$WALLET_DB_PASSWORD" <<'SQL'
REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;

-- The transfers API: read people, create transfers, change only a transfer's status.
CREATE ROLE wiremit_api LOGIN PASSWORD :'api_pw';
GRANT CONNECT ON DATABASE :"db" TO wiremit_api;
GRANT USAGE ON SCHEMA public TO wiremit_api;
GRANT SELECT ON customers, recipients, transfers TO wiremit_api;
GRANT INSERT (customer_id, recipient_id, amount, fee, idempotency_key), UPDATE (status) ON transfers TO wiremit_api;

-- The back office: read everything, settle transfers, and keep its own tables (staff, sessions) in its own schema.
CREATE ROLE wiremit_backoffice LOGIN PASSWORD :'bo_pw';
GRANT CONNECT ON DATABASE :"db" TO wiremit_backoffice;
GRANT USAGE ON SCHEMA public TO wiremit_backoffice;
GRANT SELECT ON customers, recipients, transfers TO wiremit_backoffice;
GRANT UPDATE (status) ON transfers TO wiremit_backoffice;
CREATE SCHEMA backoffice AUTHORIZATION wiremit_backoffice;
GRANT SELECT ON transfer_details, ledger_accounts, ledger_journals, ledger_entries, flags, audit_log TO wiremit_backoffice;

-- The wallet: customers' accounts, sending and cards. It can read the ledger, but can move money only through
-- ledger_post(), which refuses anything that does not balance.
CREATE ROLE wiremit_wallet LOGIN PASSWORD :'wallet_pw';
GRANT CONNECT ON DATABASE :"db" TO wiremit_wallet;
GRANT USAGE ON SCHEMA public TO wiremit_wallet;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO wiremit_wallet;
GRANT INSERT ON customers, recipients, users, sessions, kyc_checks, transfer_details, top_ups, flags, audit_log, cards, card_transactions,
    vouchers, withdrawals TO wiremit_wallet;
GRANT INSERT (customer_id, recipient_id, amount, fee, idempotency_key), UPDATE (status, payout_started_at) ON transfers TO wiremit_wallet;
GRANT UPDATE (full_name) ON recipients TO wiremit_wallet;
GRANT UPDATE ON users, kyc_checks, transfer_details, top_ups, flags, cards, vouchers, withdrawals, limits, risk_rules, fx_rates TO wiremit_wallet;
GRANT DELETE ON sessions TO wiremit_wallet;
REVOKE EXECUTE ON FUNCTION ledger_post, settle_transfer FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ledger_post TO wiremit_wallet;
SQL

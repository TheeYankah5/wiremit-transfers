#!/bin/sh
# Runs once, after schema.sql and seed.sql, when the database volume is empty.
# Each service gets its own login that can do only what that service needs. If the API were ever broken into, its
# login still could not delete a transfer, change an amount or read staff passwords.
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v db="$POSTGRES_DB" -v api_pw="$API_DB_PASSWORD" -v bo_pw="$BACKOFFICE_DB_PASSWORD" <<'SQL'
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
SQL

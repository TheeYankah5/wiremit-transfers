-- Wiremit wallet: everything beyond the brief. It builds on schema.sql and changes nothing in it.
--
--   people      users, sessions, kyc_checks
--   money       ledger_accounts, ledger_journals, ledger_entries: every cent that moves, moves here
--   sending     transfer_details, top_ups
--   agents      vouchers (cash in), withdrawals (cash out)
--   control     limits, risk_rules, fx_rates, flags, audit_log
--   cards       cards, card_transactions

-- ── People ──────────────────────────────────────────────────────────────────────────────────────────────────────────

-- Who can sign in. A customer's user points to their row in customers; staff have none.
CREATE TABLE users (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    role            TEXT        NOT NULL CHECK (role IN ('CUSTOMER', 'TELLER', 'ADMIN')),
    customer_id     BIGINT      UNIQUE REFERENCES customers (id),
    full_name       TEXT        NOT NULL CHECK (length(trim(full_name)) > 1),
    phone           TEXT        NOT NULL UNIQUE CHECK (phone ~ '^\+[0-9]{8,15}$'),
    password_hash   TEXT        NOT NULL,
    verified_at     TIMESTAMPTZ,                -- when their ID was checked; empty = not yet
    id_number_hash  TEXT        UNIQUE,         -- one ID, one account. Hashed: we only ever need to compare it
    frozen          BOOLEAN     NOT NULL DEFAULT false,
    message_channel TEXT        NOT NULL DEFAULT 'SMS' CHECK (message_channel IN ('SMS', 'WHATSAPP')),     -- where codes go
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK ((role = 'CUSTOMER') = (customer_id IS NOT NULL))
);

CREATE TABLE sessions (
    token_hash  TEXT        PRIMARY KEY,        -- a stolen database does not give away anyone's session
    user_id     BIGINT      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    expires_at  TIMESTAMPTZ NOT NULL
);
CREATE INDEX sessions_user ON sessions (user_id);

-- One attempt to prove who you are. The photos themselves go to Idswyft and are never stored here.
CREATE TABLE kyc_checks (
    id             UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id        BIGINT      NOT NULL REFERENCES users (id),
    method         TEXT        NOT NULL CHECK (method IN ('SELFIE', 'IN_PERSON')),
    status         TEXT        NOT NULL DEFAULT 'CHECKING' CHECK (status IN ('CHECKING', 'VERIFIED', 'REVIEW', 'FAILED')),
    reason         TEXT,
    name_on_id     TEXT,
    id_number_hash TEXT,
    details        TEXT,       -- what the ID says: number, date of birth, village... Encrypted: see app/vault.py
    provider_ref   TEXT,
    decided_by     BIGINT      REFERENCES users (id),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX kyc_checks_user ON kyc_checks (user_id, created_at DESC);

-- ── Money ───────────────────────────────────────────────────────────────────────────────────────────────────────────
--
-- A double-entry ledger. Money is never created or destroyed: each journal takes from some accounts exactly what it
-- gives to others, in every currency. So the balances of all accounts in a currency always add up to zero.
--
--   customer:7     what customer 7 has
--   system:HELD    money set aside for transfers that are still PENDING
--   system:FEES    what Wiremit has earned
--   system:FX      Wiremit's side of currency conversions
--   system:RAILS   what moved through EcoCash, OneMoney, banks and the others
--   system:CASH    what moved through the tellers' tills
--   system:CARDS   what was spent with cards
--   system:VOUCHERS  cash vouchers that agents have sold and nobody has used yet

CREATE TABLE ledger_accounts (
    id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner     TEXT          NOT NULL CHECK (owner ~ '^(customer:[0-9]+|system:(HELD|FEES|FX|RAILS|CASH|CARDS|VOUCHERS))$'),
    currency  TEXT          NOT NULL CHECK (currency IN ('USD', 'ZWG', 'ZAR', 'GBP')),
    balance   NUMERIC(14,2) NOT NULL DEFAULT 0,
    UNIQUE (owner, currency),
    -- A customer can never spend what they do not have, whatever a program tries to do.
    CONSTRAINT ledger_no_overdraft CHECK (owner LIKE 'system:%' OR balance >= 0)
);

CREATE TABLE ledger_journals (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind        TEXT        NOT NULL,
    reference   TEXT        NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- The same event can only be booked once: a top-up reported twice is credited once.
    CONSTRAINT ledger_once UNIQUE (kind, reference)
);

CREATE TABLE ledger_entries (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    journal_id     BIGINT        NOT NULL REFERENCES ledger_journals (id),
    account_id     BIGINT        NOT NULL REFERENCES ledger_accounts (id),
    amount         NUMERIC(14,2) NOT NULL CHECK (amount <> 0),
    balance_after  NUMERIC(14,2) NOT NULL
);
CREATE INDEX ledger_entries_account ON ledger_entries (account_id, id DESC);
CREATE INDEX ledger_entries_journal ON ledger_entries (journal_id);

-- The only way to move money. No service may write to the ledger tables; they may only call this (see roles.sh).
--   SELECT ledger_post('TOP_UP', '17', '[{"owner": "system:RAILS", "currency": "USD", "amount": "-50.00"},
--                                        {"owner": "customer:7",   "currency": "USD", "amount":  "50.00"}]');
CREATE FUNCTION ledger_post(p_kind TEXT, p_reference TEXT, p_lines JSONB) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    journal BIGINT;
    line    RECORD;
    account RECORD;
BEGIN
    IF EXISTS (
        SELECT 1 FROM jsonb_to_recordset(p_lines) AS l (owner TEXT, currency TEXT, amount NUMERIC(14,2))
        GROUP BY l.currency HAVING sum(l.amount) <> 0
    ) THEN
        RAISE EXCEPTION 'ledger journal % % does not balance', p_kind, p_reference USING ERRCODE = 'check_violation';
    END IF;

    INSERT INTO ledger_journals (kind, reference) VALUES (p_kind, p_reference) RETURNING id INTO journal;

    -- Always in the same order, so that two journals touching the same accounts wait for each other instead of deadlocking.
    FOR line IN
        SELECT l.owner, l.currency, l.amount
        FROM jsonb_to_recordset(p_lines) AS l (owner TEXT, currency TEXT, amount NUMERIC(14,2))
        ORDER BY l.owner, l.currency
    LOOP
        INSERT INTO ledger_accounts (owner, currency) VALUES (line.owner, line.currency) ON CONFLICT DO NOTHING;
        UPDATE ledger_accounts SET balance = balance + line.amount
            WHERE owner = line.owner AND currency = line.currency RETURNING id, balance INTO account;
        INSERT INTO ledger_entries (journal_id, account_id, amount, balance_after)
            VALUES (journal, account.id, line.amount, account.balance);
    END LOOP;
    RETURN journal;
END;
$$;

-- ── Sending ─────────────────────────────────────────────────────────────────────────────────────────────────────────

-- How a transfer made in the app reaches the other person. Transfers made with the brief's API have no row here.
CREATE TABLE transfer_details (
    transfer_id            BIGINT        PRIMARY KEY REFERENCES transfers (id),
    method                 TEXT          NOT NULL CHECK (method IN ('WALLET', 'CASH', 'ECOCASH', 'ONEMONEY', 'INNBUCKS', 'OMARI', 'BANK')),
    account                TEXT,                       -- the phone or bank account number it goes to
    recipient_customer_id  BIGINT        REFERENCES customers (id),     -- once we know they have a Wiremit account
    receive_currency       TEXT          NOT NULL CHECK (receive_currency IN ('USD', 'ZWG', 'ZAR', 'GBP')),
    rate                   NUMERIC(16,6) NOT NULL CHECK (rate > 0),     -- what they get for 1 USD, fixed when it was sent
    receive_amount         NUMERIC(14,2) NOT NULL CHECK (receive_amount > 0),
    -- Where a PENDING transfer is waiting. Once the transfer is PAID, FAILED or CANCELLED, this no longer matters.
    stage                  TEXT          NOT NULL CHECK (stage IN (
                               'AWAITING_PAYMENT',     -- the sender has not yet approved it on EcoCash or wherever
                               'IN_REVIEW',            -- flagged: an admin looks first
                               'WAITING_FOR_ACCOUNT',  -- they have no Wiremit account yet
                               'WAITING_FOR_ID',       -- they have one, but have not proved who they are
                               'READY_TO_COLLECT',     -- cash is waiting at an agent
                               'SENDING')),            -- on its way to EcoCash, a bank...
    held                   BOOLEAN       NOT NULL DEFAULT false,        -- is the sender's money in system:HELD?
    claim_code_hash        TEXT,
    note                   TEXT
);
CREATE INDEX transfer_details_stage ON transfer_details (stage);

-- Money coming in from outside: into the sender's wallet, or straight into one transfer.
CREATE TABLE top_ups (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reference    UUID          NOT NULL UNIQUE DEFAULT gen_random_uuid(),   -- what we call it when we talk to the provider
    customer_id  BIGINT        NOT NULL REFERENCES customers (id),
    transfer_id  BIGINT        UNIQUE REFERENCES transfers (id),
    source       TEXT          NOT NULL CHECK (source IN ('ECOCASH', 'ONEMONEY', 'INNBUCKS', 'OMARI', 'BANK')),
    account      TEXT          NOT NULL,
    currency     TEXT          NOT NULL CHECK (currency IN ('USD', 'ZWG')),
    amount       NUMERIC(12,2) NOT NULL CHECK (amount > 0),
    status       TEXT          NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'PAID', 'FAILED')),
    reason       TEXT,
    created_at   TIMESTAMPTZ   NOT NULL DEFAULT now()
);
CREATE INDEX top_ups_pending ON top_ups (created_at) WHERE status = 'PENDING';

-- Books the money when a transfer is decided, whichever service decided it: the wallet, the brief's API or the back
-- office. So a transfer cannot be PAID without the money leaving, or CANCELLED without the sender getting it back.
CREATE FUNCTION settle_transfer() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    d           transfer_details;
    destination TEXT;
    lines       JSONB;
BEGIN
    SELECT * INTO d FROM transfer_details WHERE transfer_id = NEW.id;
    IF NOT FOUND OR NOT d.held THEN
        RETURN NULL;        -- no money was set aside, so there is none to move
    END IF;

    lines := jsonb_build_array(jsonb_build_object('owner', 'system:HELD', 'currency', 'USD', 'amount', -NEW.total));
    IF NEW.status = 'PAID' THEN
        destination := CASE d.method WHEN 'WALLET' THEN 'customer:' || d.recipient_customer_id
                                     WHEN 'CASH'   THEN 'system:CASH'
                                     ELSE 'system:RAILS' END;
        lines := lines || jsonb_build_object('owner', 'system:FEES', 'currency', 'USD', 'amount', NEW.fee);
        IF d.receive_currency = 'USD' THEN
            lines := lines || jsonb_build_object('owner', destination, 'currency', 'USD', 'amount', NEW.amount);
        ELSE
            lines := lines || jsonb_build_object('owner', 'system:FX', 'currency', 'USD', 'amount', NEW.amount)
                           || jsonb_build_object('owner', 'system:FX', 'currency', d.receive_currency, 'amount', -d.receive_amount)
                           || jsonb_build_object('owner', destination, 'currency', d.receive_currency, 'amount', d.receive_amount);
        END IF;
    ELSE
        lines := lines || jsonb_build_object('owner', 'customer:' || NEW.customer_id, 'currency', 'USD', 'amount', NEW.total);
    END IF;
    PERFORM ledger_post(NEW.status, 'transfer:' || NEW.id, lines);
    RETURN NULL;
END;
$$;

CREATE TRIGGER transfers_settle
    AFTER UPDATE OF status ON transfers
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status) EXECUTE FUNCTION settle_transfer();

-- ── Agents ──────────────────────────────────────────────────────────────────────────────────────────────────────────

-- Cash in. A customer gives an agent cash and gets a QR code; whoever scans it in the app first has the money.
CREATE TABLE vouchers (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code_hash   TEXT          NOT NULL UNIQUE,      -- the code itself is only on the paper
    currency    TEXT          NOT NULL CHECK (currency IN ('USD', 'ZWG', 'ZAR')),
    amount      NUMERIC(12,2) NOT NULL CHECK (amount > 0),
    status      TEXT          NOT NULL DEFAULT 'UNUSED' CHECK (status IN ('UNUSED', 'USED', 'VOID')),
    sold_by     BIGINT        NOT NULL REFERENCES users (id),
    used_by     BIGINT        REFERENCES customers (id),
    created_at  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ   NOT NULL DEFAULT now() + interval '30 days',
    CHECK ((status = 'USED') = (used_by IS NOT NULL))
);

-- Cash out. The teller types the amount, the customer's phone gets a code, and the teller needs that code to pay.
CREATE TABLE withdrawals (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id  BIGINT        NOT NULL REFERENCES customers (id),
    currency     TEXT          NOT NULL CHECK (currency IN ('USD', 'ZWG', 'ZAR')),
    amount       NUMERIC(12,2) NOT NULL CHECK (amount > 0),
    usd_value    NUMERIC(12,2) NOT NULL CHECK (usd_value >= 0),     -- counts towards the daily and monthly limits
    status       TEXT          NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'PAID')),
    teller       BIGINT        NOT NULL REFERENCES users (id),
    created_at   TIMESTAMPTZ   NOT NULL DEFAULT now()
);
CREATE INDEX withdrawals_customer ON withdrawals (customer_id, created_at DESC);

-- ── Control ─────────────────────────────────────────────────────────────────────────────────────────────────────────

-- How much a customer may send, in USD. Admins change these in the app. (The brief's 10 to 1,000 always applies too.)
CREATE TABLE limits (
    tier          TEXT          PRIMARY KEY CHECK (tier IN ('UNVERIFIED', 'VERIFIED')),
    per_transfer  NUMERIC(12,2) NOT NULL CHECK (per_transfer >= 0),
    per_day       NUMERIC(12,2) NOT NULL CHECK (per_day >= per_transfer),
    per_month     NUMERIC(12,2) NOT NULL CHECK (per_month >= per_day)
);
INSERT INTO limits VALUES ('UNVERIFIED', 50, 50, 100), ('VERIFIED', 1000, 2000, 10000);

-- When to stop a transfer and ask an admin. One row.
CREATE TABLE risk_rules (
    only_row       BOOLEAN       PRIMARY KEY DEFAULT true CHECK (only_row),
    large_amount   NUMERIC(12,2) NOT NULL CHECK (large_amount > 0),     -- this much or more in one transfer
    many_per_hour  INTEGER       NOT NULL CHECK (many_per_hour > 0)     -- this many transfers or more within an hour
);
INSERT INTO risk_rules (large_amount, many_per_hour) VALUES (800, 20);

-- Sample exchange rates, for admins to change. Wiremit keeps the margin.
CREATE TABLE fx_rates (
    currency        TEXT          PRIMARY KEY CHECK (currency IN ('ZWG', 'ZAR', 'GBP')),
    per_usd         NUMERIC(16,6) NOT NULL CHECK (per_usd > 0),
    margin_percent  NUMERIC(5,2)  NOT NULL CHECK (margin_percent BETWEEN 0 AND 20),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT now()
);
INSERT INTO fx_rates (currency, per_usd, margin_percent) VALUES ('ZWG', 26.50, 1.5), ('ZAR', 17.20, 1.5), ('GBP', 0.75, 1.5);

CREATE TABLE flags (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id  BIGINT      NOT NULL REFERENCES transfers (id),
    reason       TEXT        NOT NULL,
    status       TEXT        NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'CLEARED', 'REJECTED')),
    decided_by   BIGINT      REFERENCES users (id),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX flags_open ON flags (created_at) WHERE status = 'OPEN';
CREATE INDEX flags_transfer ON flags (transfer_id);

-- What staff did, and when. Never changed or deleted.
CREATE TABLE audit_log (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     BIGINT      NOT NULL REFERENCES users (id),
    action      TEXT        NOT NULL,
    detail      TEXT        NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ── Cards ───────────────────────────────────────────────────────────────────────────────────────────────────────────

-- Virtual cards spend from the owner's USD wallet. The card number and security code stay with the card issuer; we keep
-- a token that stands for the card, and the last four digits to show.
CREATE TABLE cards (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id    BIGINT        NOT NULL REFERENCES customers (id),
    issuer_token   TEXT          NOT NULL UNIQUE,
    label          TEXT          NOT NULL,
    last4          TEXT          NOT NULL CHECK (last4 ~ '^[0-9]{4}$'),
    expires        TEXT          NOT NULL,
    status         TEXT          NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'FROZEN', 'CLOSED')),
    monthly_limit  NUMERIC(12,2) NOT NULL CHECK (monthly_limit > 0),
    created_at     TIMESTAMPTZ   NOT NULL DEFAULT now()
);
CREATE INDEX cards_customer ON cards (customer_id);

CREATE TABLE card_transactions (
    id          TEXT          PRIMARY KEY,      -- the issuer's number for it
    card_id     BIGINT        NOT NULL REFERENCES cards (id),
    merchant    TEXT          NOT NULL,
    amount      NUMERIC(12,2) NOT NULL CHECK (amount > 0),
    approved    BOOLEAN       NOT NULL,
    reason      TEXT,
    created_at  TIMESTAMPTZ   NOT NULL DEFAULT now()
);
CREATE INDEX card_transactions_card ON card_transactions (card_id, created_at DESC);

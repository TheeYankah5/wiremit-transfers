-- Wiremit transfers: database schema (PostgreSQL 16)
--
-- Two services write to `transfers` (the API cancels, the back office settles), so the rules that protect
-- money live here, where neither service can skip them.

CREATE TABLE customers (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name   TEXT        NOT NULL CHECK (length(trim(full_name)) > 0),
    email       TEXT        CHECK (position('@' IN email) > 1),     -- optional: many customers only have a phone
    phone       TEXT        NOT NULL UNIQUE CHECK (phone ~ '^\+[0-9]{8,15}$'),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- One account per email address, whatever the capitals.
CREATE UNIQUE INDEX customers_email_key ON customers (lower(email));

CREATE TABLE recipients (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id  BIGINT      NOT NULL REFERENCES customers (id) ON DELETE RESTRICT,
    full_name    TEXT        NOT NULL CHECK (length(trim(full_name)) > 0),
    phone        TEXT        NOT NULL CHECK (phone ~ '^\+[0-9]{8,15}$'),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- A customer saves each number once.
    UNIQUE (customer_id, phone),
    -- Lets transfers reference (recipient, owner) as a pair. See the foreign key below.
    UNIQUE (id, customer_id)
);

CREATE TABLE transfers (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id      BIGINT        NOT NULL REFERENCES customers (id) ON DELETE RESTRICT,
    recipient_id     BIGINT        NOT NULL,
    -- Money is NUMERIC, never a float: 0.1 + 0.2 must be exactly 0.3.
    amount           NUMERIC(12,2) NOT NULL CHECK (amount BETWEEN 10 AND 1000),
    fee              NUMERIC(12,2) NOT NULL CHECK (fee > 0),
    -- Worked out by the database, so total can never disagree with amount + fee.
    total            NUMERIC(12,2) GENERATED ALWAYS AS (amount + fee) STORED,
    status           TEXT          NOT NULL DEFAULT 'PENDING'
                                   CHECK (status IN ('PENDING', 'PAID', 'FAILED', 'CANCELLED')),
    -- Sent by the client so that a retried request cannot pay twice. Optional.
    idempotency_key  TEXT          CHECK (length(idempotency_key) BETWEEN 8 AND 100),
    created_at       TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ   NOT NULL DEFAULT now(),
    -- Set while a payout is on its way to EcoCash, a bank and so on. From then on it is too late to cancel.
    payout_started_at TIMESTAMPTZ,

    -- The recipient must belong to the customer who is paying. A plain foreign key on recipient_id would let
    -- customer A send to customer B's recipient; this one makes that impossible.
    CONSTRAINT transfers_recipient_belongs_to_customer
        FOREIGN KEY (recipient_id, customer_id) REFERENCES recipients (id, customer_id) ON DELETE RESTRICT,
    -- NULLs are distinct in PostgreSQL, so transfers without a key never clash.
    CONSTRAINT transfers_idempotency UNIQUE (customer_id, idempotency_key)
);

-- "A customer's transfers, newest first". id breaks ties between equal timestamps.
CREATE INDEX transfers_customer_newest ON transfers (customer_id, created_at DESC, id DESC);
-- The stuck-transfer query reads only PENDING rows, which stay few while the table grows. A partial index stays small.
CREATE INDEX transfers_pending_oldest ON transfers (created_at) WHERE status = 'PENDING';
-- The monthly report reads by date.
CREATE INDEX transfers_created_at ON transfers (created_at);

-- PENDING is the only status that can change, and the money and the people on a transfer never change.
CREATE FUNCTION guard_transfer_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.id, NEW.customer_id, NEW.recipient_id, NEW.amount, NEW.fee, NEW.created_at)
       IS DISTINCT FROM
       (OLD.id, OLD.customer_id, OLD.recipient_id, OLD.amount, OLD.fee, OLD.created_at) THEN
        RAISE EXCEPTION 'transfer % cannot be edited: only its status can change', OLD.id
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status <> OLD.status AND OLD.status <> 'PENDING' THEN
        RAISE EXCEPTION 'transfer % is already %', OLD.id, OLD.status
            USING ERRCODE = 'check_violation';
    END IF;
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER transfers_guard_update
    BEFORE UPDATE ON transfers
    FOR EACH ROW EXECUTE FUNCTION guard_transfer_update();

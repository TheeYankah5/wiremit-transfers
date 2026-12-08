-- Task 1 queries. The back office runs this same file (Reports page); it finds each query by its "name:" line.
-- Run them all:  make queries

-- name: stuck_pending
-- title: (a) PENDING transfers older than 1 hour
SELECT t.id          AS transfer_id,
       c.full_name   AS customer,
       r.full_name   AS recipient,
       t.amount,
       t.created_at,
       date_trunc('second', now() - t.created_at) AS waiting
FROM transfers t
JOIN customers  c ON c.id = t.customer_id
JOIN recipients r ON r.id = t.recipient_id
WHERE t.status = 'PENDING'
  AND t.created_at < now() - interval '1 hour'
ORDER BY t.created_at;

-- name: monthly_totals
-- title: (b) Total amount and fees per customer this month, highest first
-- FAILED and CANCELLED transfers are left out, because no money moved. "This month" is the calendar month in Harare.
SELECT c.id          AS customer_id,
       c.full_name   AS customer,
       count(*)      AS transfers,
       sum(t.amount) AS total_amount,
       sum(t.fee)    AS total_fees
FROM transfers t
JOIN customers c ON c.id = t.customer_id
WHERE t.status IN ('PENDING', 'PAID')
  AND t.created_at >= date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare'
GROUP BY c.id, c.full_name
ORDER BY total_amount DESC, c.id;

-- name: never_sent
-- title: (c) Customers who have never sent a transfer
-- NOT EXISTS stops at the first match and, unlike NOT IN, is not caught out by NULLs.
SELECT c.id AS customer_id, c.full_name AS customer, c.email, c.created_at AS joined
FROM customers c
WHERE NOT EXISTS (SELECT 1 FROM transfers t WHERE t.customer_id = c.id)
ORDER BY c.id;

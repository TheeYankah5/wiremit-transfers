-- Sample data. Every person, number and address here is made up.
--
-- Dates are relative to now(), so the three queries always have something to show, on any day:
--   "this month" rows sit at a fraction of the time since the month began (even on the 1st they are in this month and
--   in the past); "last month" rows are counted back from the start of this month.

INSERT INTO customers (full_name, email, phone) VALUES
    ('Tariro Moyo',      'tariro@example.com',   '+263770000001'),   -- 1
    ('Farai Ndlovu',     'farai@example.com',    '+263770000002'),   -- 2
    ('Rudo Chikafu',     'rudo@example.com',     '+263770000003'),   -- 3
    ('Simba Dube',       'simba@example.com',    '+263770000004'),   -- 4: saved a recipient, never sent
    ('Nyasha Banda',     'nyasha@example.com',   '+263770000005');   -- 5: brand new, no recipients

INSERT INTO recipients (customer_id, full_name, phone) VALUES
    (1, 'Chipo Moyo',    '+263780000001'),   -- 1
    (1, 'Blessing Sithole', '+263780000002'),   -- 2
    (2, 'Themba Ndlovu', '+27820000003'),    -- 3
    (3, 'Kuda Chikafu',  '+447700900004'),   -- 4
    (3, 'Anesu Gumbo',   '+263780000005'),   -- 5
    (4, 'Lindiwe Dube',  '+263780000006');   -- 6

WITH m AS (
    SELECT date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare' AS start
)
INSERT INTO transfers (customer_id, recipient_id, amount, fee, status, created_at)
SELECT v.customer_id, v.recipient_id, v.amount, v.fee, v.status, v.created_at
FROM m, LATERAL (VALUES
    -- last month and before
    (1, 1,  250.00,  7.50, 'PAID',      m.start - interval '39 days 14 hours'),
    (2, 3,  100.00,  3.00, 'PAID',      m.start - interval '19 days 9 hours'),
    (3, 4,   66.67,  2.00, 'FAILED',    m.start - interval '11 days 6 hours'),
    (1, 2,   80.00,  2.40, 'CANCELLED', m.start - interval '4 days 13 hours'),
    -- earlier this month
    (1, 1,  500.00, 15.00, 'PAID',      m.start + (now() - m.start) * 0.10),
    (3, 5, 1000.00, 30.00, 'PAID',      m.start + (now() - m.start) * 0.20),
    (2, 3,   10.00,  2.00, 'PAID',      m.start + (now() - m.start) * 0.30),
    (2, 3,  150.00,  4.50, 'FAILED',    m.start + (now() - m.start) * 0.40),
    (3, 4,   75.50,  2.27, 'CANCELLED', m.start + (now() - m.start) * 0.50),
    -- today: two stuck for over an hour, two that are not
    (1, 2,  120.00,  3.60, 'PENDING',   now() - interval '3 hours'),
    (2, 3,   50.00,  2.00, 'PENDING',   now() - interval '90 minutes'),
    (1, 1,  200.00,  6.00, 'PENDING',   now() - interval '20 minutes'),
    (3, 5,   45.00,  2.00, 'PENDING',   now() - interval '5 minutes')
) AS v (customer_id, recipient_id, amount, fee, status, created_at)
ORDER BY v.created_at;

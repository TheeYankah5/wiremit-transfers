# Wiremit transfers

Customers send USD to recipients they have saved. The fee is 3%, and at least $2.00.

**The brief comes first.** Tasks 1 to 4 are in their own files, listed below, and the brief's API is its own service. On
top of them is a wallet app that uses the same `transfers` table and the same fee, to show where a transfer's money comes from and
how the other person gets it. Reviewing it is optional.

## Where each task is

| Task | Files | Check it |
|---|---|---|
| 1. Database | [schema.sql](db/schema.sql), [seed.sql](db/seed.sql), [queries.sql](db/queries.sql) | `make queries` |
| 2. Fee | [fees.py](shared/wiremit_common/fees.py), [its tests](shared/tests/test_fees.py) | `make test` |
| 3. API | [services/api/](services/api/), [its tests](services/api/tests/) | http://localhost:8088/docs |
| 4. Run it anywhere | [Dockerfile](services/api/Dockerfile), [docker-compose.yml](docker-compose.yml), [.env.example](.env.example), [CI](.github/workflows/ci.yml) | the steps below |

## Start it

You need [Docker](https://docs.docker.com/get-docker/).

```sh
cp .env.example .env
docker compose up --build
```

The first start takes a few minutes. It loads the schema and sample data by itself. `make up` does the same with random
passwords. `make reset` deletes everything, so the next start begins again from the sample data.

## Try the brief's API

```sh
curl localhost:8088/health
curl -X POST localhost:8088/transfers -H 'Content-Type: application/json' \
     -d '{"customerId": 1, "recipientId": 1, "amount": 100}'
curl -X PATCH localhost:8088/transfers/14/cancel
curl 'localhost:8088/customers/1/transfers?status=PENDING'
```

Or try each endpoint in Swagger at http://localhost:8088/docs. `make demo` goes through Task 5 step by step: create a
transfer, try invalid ones, cancel, run the three queries, then hit the rate limit.

## Sign in and look around

Open http://localhost:8088/sign-in. Each demo account has a button there, so there is nothing to type. To type one
instead, the password is `demo-password`.

| Account | Phone | What to try |
|---|---|---|
| Customer | 0770000001 | Send to a wallet, EcoCash, a bank or for cash pickup, in another currency. Top up with a voucher code. Make a virtual card. Withdraw with a one-time code. |
| New customer | 0770000005 | Check an ID with a photo and a selfie, then see its details on the profile. |
| Teller | 0770000010 | Sell a cash voucher with a QR code. Pay out a withdrawal once the customer reads out their code. |
| Admin | 0770000011 | Decide on flagged transfers. Set limits, exchange rates and when to flag. |

No real SMS is sent: codes and messages appear under **Demo messages**, at the bottom right.

In the back office (http://localhost:8088/backoffice/, login in `.env`), staff mark the brief's transfers PAID or FAILED
and see the three queries as a report. All API documentation and a Postman collection are at /developers.

## Run the tests

```sh
make test
```

This needs only Docker. The tests use a real PostgreSQL and Redis, because the database rules and the rate limiter most
need testing. GitHub Actions runs them on every push, and also starts everything from this README and scans for leaks.

## Where I focused, and why

**Backend.** In a money service, the worst bugs are paying twice and cancelling something already paid, so that is
where most of the time went:

- **Cancelling cannot race with paying.** The check and the change are one SQL statement. If staff mark a transfer PAID
  at the moment the customer cancels, exactly one of them wins.
- **Retrying cannot pay twice.** `POST /transfers` accepts an `Idempotency-Key` header, enforced by a unique constraint.
- **The database enforces the rules too.** A recipient must belong to the paying customer, the total is always
  amount + fee, and a settled transfer can never change, whichever service is writing.

**Then the wallet, to finish the story.** The brief's transfer is the middle of a journey: it assumes the customer
already has money, and it ends at PENDING. The wallet adds both ends, so one transfer can be followed from cash in to
cash out. Every send in the app is a row in the brief's `transfers` table, priced by the same `calculate_fee`.

- **Money in:** EcoCash, a bank, or cash given to an agent for a QR voucher.
- **Money out:** EcoCash, a bank, or cash from a teller, released only by a code sent to the customer's phone.
- **Who the customer is:** an ID photo and a selfie, checked through Idswyft.
- **Sign-in:** customers see only their own money; staff see only what their role allows.

[How the wallet works](docs/how-it-works.md) covers each step, the ledger and security.

## How it fits together

```mermaid
flowchart LR
    browser([Browser]) --> nginx
    nginx --> web[web<br/>Next.js]
    nginx --> api[api<br/>FastAPI<br/>the brief]
    nginx --> wallet[wallet<br/>FastAPI]
    nginx --> backoffice[backoffice<br/>Django]
    api & wallet & backoffice --> db[(PostgreSQL)]
    api & wallet & backoffice --> redis[(Redis)]
    wallet <--> sandbox[sandbox<br/>pretend EcoCash, banks,<br/>SMS, cards, Idswyft]
```

Only nginx is reachable. It limits requests per IP address, then Redis limits each action (10 new transfers or 5
sign-in attempts a minute). Each service's database login can do only its own job. The services share one database, so
they are not fully independent; at this size, keeping money under one set of rules is worth more.

## What was wrong with `calculate_fee`

1. `0.3` is 30%, not 3%.
2. `fee == 2` compares instead of assigning, so the minimum was never applied.
3. `round(fee)` rounds to whole dollars and loses the cents.
4. Python's `round` sends halves to the nearest even number. Fees now round half up.
5. Floats cannot hold most cents exactly. It now uses `Decimal`, and refuses anything else.

## Assumptions

- The brief's five endpoints need no sign-in, because the brief does not mention one. Set `API_KEY` in `.env` to require a
  key. The wallet app always needs a sign-in.
- Query (b) leaves out FAILED and CANCELLED transfers, because no money moved. Months follow Harare time.
- In query (c), any transfer counts as "sent", even a cancelled one.
- An unknown customer or recipient in `POST /transfers` is invalid input, so it returns 400. An unknown customer in
  `GET /customers/{id}/transfers` returns 404.
- Amounts are returned as text (`"3.00"`), because many clients read JSON numbers as floats.
- The brief's fee is for transfers. Vouchers and cash withdrawals at an agent are free.
- I added `GET /quotes`, which says what a transfer would cost.

## Not finished

- EcoCash, banks, SMS and cards are stand-ins. The sandbox shows everyone's codes, so it must never be on the internet.
- Idswyft is called for real when `.env` has a key, but has only run against the sandbox.

## What I would do next

1. Connect the real providers, one at a time.
2. Two-step sign-in for staff, and a second person to approve large decisions.
3. HTTPS, with a real domain.
4. Schema migrations. The `.sql` files create a new database but cannot upgrade an existing one.
5. Metrics, and an alert when transfers stay PENDING for over an hour or the books do not balance.

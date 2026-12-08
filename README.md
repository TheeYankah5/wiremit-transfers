# Wiremit transfers

Customers send USD to recipients they have saved. The fee is 3%, and at least $2.00.

## Start it

You need [Docker](https://docs.docker.com/get-docker/).

```sh
cp .env.example .env
docker compose up --build
```

The first start takes a few minutes. It loads the schema and sample data by itself.

| Open | What it is |
|---|---|
| http://localhost:8088 | Web app |
| http://localhost:8088/docs | API documentation, where you can try each endpoint |
| http://localhost:8088/backoffice/ | Staff back office. The login is in `.env` |

`make up` does the same with random passwords. `make reset` goes back to the sample data.

## Try it

```sh
curl -X POST localhost:8088/transfers -H 'Content-Type: application/json' \
     -d '{"customerId": 1, "recipientId": 1, "amount": 100}'

curl -X PATCH localhost:8088/transfers/14/cancel
curl 'localhost:8088/customers/1/transfers?status=PENDING'
```

`make queries` runs the three SQL queries. `make demo` walks through everything, including the rate limit.

## Run the tests

```sh
make test
```

This needs only Docker. The tests use a real PostgreSQL and Redis, because the database rules and the rate limiter are
what most need testing. GitHub Actions runs the same command on every push.

## How it fits together

```mermaid
flowchart LR
    browser([Browser]) --> nginx
    nginx --> web[web<br/>Next.js]
    nginx --> api[api<br/>FastAPI]
    nginx --> backoffice[backoffice<br/>Django]
    api --> db[(PostgreSQL)]
    backoffice --> db
    api --> redis[(Redis)]
    backoffice --> redis
```

| Folder | What is in it |
|---|---|
| [db/](db/) | Task 1: [schema.sql](db/schema.sql), [seed.sql](db/seed.sql), [queries.sql](db/queries.sql), and the database logins |
| [shared/](shared/) | Task 2: [the fee calculation](shared/wiremit_common/fees.py), and the rate limiter |
| [services/api/](services/api/) | Task 3: the API |
| [services/backoffice/](services/backoffice/) | Staff mark transfers PAID or FAILED, and see the three queries as a report |
| [web/](web/) | The web app |

The API and the back office are separate because they have different users and different risks. Customers' traffic
cannot slow down or reach the staff tools, and each has a database login that can do only its own job.

## Where I focused

**Backend.** In a money service, the worst bugs are paying twice and cancelling something already paid, so that is
where the time went:

- **Cancelling cannot race with paying.** The check and the change are one SQL statement. If staff mark a transfer PAID
  at the moment the customer cancels, exactly one of them wins.
- **Retrying cannot pay twice.** `POST /transfers` accepts an `Idempotency-Key` header, enforced by a unique constraint.
- **The database enforces the rules too.** A recipient must belong to the paying customer, the total is always
  amount + fee, and a settled transfer can never change, whichever service is writing.

## What was wrong with `calculate_fee`

1. `0.3` is 30%, not 3%.
2. `fee == 2` compares instead of assigning, so the minimum was never applied.
3. `round(fee)` rounds to whole dollars and loses the cents.
4. Python's `round` sends halves to the nearest even number. Fees now round half up.
5. Floats cannot hold most cents exactly. It now uses `Decimal`, and refuses anything else.

## Security

- **Rate limits:** nginx per IP address, then Redis per action (10 new transfers a minute, 5 sign-in attempts a minute).
- **Network:** only nginx can be reached. PostgreSQL and Redis are on a network with no way out.
- **Database:** the API's login cannot delete anything or change an amount.
- **Containers:** no root, read-only disk, no Linux privileges.
- **Secrets:** only in `.env`, which is not committed. CI scans the whole history for leaks.

## Assumptions

- There is no customer sign-in, because the brief does not mention one. The web app lets you pick a customer instead.
- Query (b) leaves out FAILED and CANCELLED transfers, because no money moved. Months follow Harare time.
- In query (c), any transfer counts as "sent", even a cancelled one.
- An unknown customer or recipient in `POST /transfers` is invalid input, so it returns 400. An unknown customer in
  `GET /customers/{id}/transfers` returns 404.
- Amounts are returned as text (`"3.00"`), because many clients read JSON numbers as floats.
- I added `GET /quotes`, `GET /customers` and `GET /customers/{id}/recipients` for the web app.

## What I would do next

1. **Customer sign-in.** Today anyone who can reach the API can see and cancel any transfer, so it must not go live
   without this.
2. HTTPS, with a real domain.
3. Really paying out: send transfers to a payment provider and record its answer, instead of staff marking them by hand.
4. Schema migrations. `schema.sql` creates a new database but cannot upgrade an existing one.
5. Metrics and an alert when transfers stay PENDING for over an hour.

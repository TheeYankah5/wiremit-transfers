# Wiremit transfers

Customers send USD to recipients they have saved. The fee is 3%, and at least $2.00.

This repository has two parts. **The brief** (Tasks 1 to 4) stands on its own in `db/schema.sql`, `shared/`, and
`services/api/`. **Beyond the brief** is a wallet app built on top of it: see [How the wallet works](docs/how-it-works.md).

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
| http://localhost:8088/docs | The brief's API in Swagger, where you can try each endpoint |
| http://localhost:8088/developers | All API documentation, and the Postman collection |
| http://localhost:8088/backoffice/ | Staff back office. The login is in `.env` |

Click a demo account on the sign-in page, or type one of these. The password is `demo-password`, unless you changed it in
`.env`.

| Phone | Who |
|---|---|
| 0770000001 | Tariro, a customer with money and a checked ID |
| 0770000005 | Nyasha, a new customer |
| 0770000010 | A teller |
| 0770000011 | An admin |

Codes and other messages appear under **Demo messages**, at the bottom right.

`make up` does the same with random passwords. `make reset` goes back to the sample data.

## Try it

```sh
curl -X POST localhost:8088/transfers -H 'Content-Type: application/json' \
     -d '{"customerId": 1, "recipientId": 1, "amount": 100}'

curl -X PATCH localhost:8088/transfers/14/cancel
curl 'localhost:8088/customers/1/transfers?status=PENDING'
```

`make queries` runs the three SQL queries. `make demo` walks through the brief, including the rate limit. `make postman`
runs the Postman collection, which covers the wallet too.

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
    nginx --> api[api<br/>FastAPI<br/>the brief]
    nginx --> wallet[wallet<br/>FastAPI]
    nginx --> backoffice[backoffice<br/>Django]
    api & wallet & backoffice --> db[(PostgreSQL)]
    api & wallet & backoffice --> redis[(Redis)]
    wallet <--> sandbox[sandbox<br/>pretend EcoCash, banks,<br/>SMS, cards, Idswyft]
```

| Folder | What is in it |
|---|---|
| [db/](db/) | Task 1: [schema.sql](db/schema.sql), [seed.sql](db/seed.sql), [queries.sql](db/queries.sql), and the database logins |
| [shared/](shared/) | Task 2: [the fee calculation](shared/wiremit_common/fees.py), and the rate limiter |
| [services/api/](services/api/) | Task 3: the API |
| [services/backoffice/](services/backoffice/) | Staff settle the brief's transfers, see the three queries as a report, and look through the ledger |
| [services/wallet/](services/wallet/) | Beyond the brief: accounts, ID checks, sending, currencies, cards, tellers and admins |
| [services/sandbox/](services/sandbox/) | Beyond the brief: stand-ins for the companies Wiremit would connect to |
| [web/](web/) | The web app |

The services are separate because they have different users and different risks. Each has a database login that can do
only its own job. They do share one database, so strictly they are not independent microservices; at this size, keeping
money in one place, under one set of rules, is worth more.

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
- **Money:** services move it only through one database function, which refuses anything that does not balance.
- **Sign-in:** slow password hashes, hashed sessions, and cookies that scripts and other sites cannot use.
- **Privacy:** ID photos, selfies and card numbers are never stored. What an ID says is encrypted.
- **Withdrawals:** always need a one-time code from the customer's own phone.
- **Network:** only nginx can be reached. PostgreSQL and Redis are on a network with no way out.
- **Database:** the API's login cannot delete anything or change an amount.
- **Containers:** no root, read-only disk, no Linux privileges.
- **Secrets:** only in `.env`, which is not committed. CI scans the whole history for leaks.

## Assumptions

- The brief's five endpoints need no sign-in, because the brief does not mention one. Set `API_KEY` in `.env` to require a
  key. The wallet app always needs a sign-in.
- Query (b) leaves out FAILED and CANCELLED transfers, because no money moved. Months follow Harare time.
- The brief's fee is for transfers. Vouchers and cash withdrawals at an agent are free.
- In query (c), any transfer counts as "sent", even a cancelled one.
- An unknown customer or recipient in `POST /transfers` is invalid input, so it returns 400. An unknown customer in
  `GET /customers/{id}/transfers` returns 404.
- Amounts are returned as text (`"3.00"`), because many clients read JSON numbers as floats.
- I added `GET /quotes`, which says what a transfer would cost.

## What I would do next

1. **Real providers.** EcoCash, banks, SMS and cards are all pretend. The sandbox shows everyone's SMS codes to anyone who
   can open it, so it must never be on the internet.
2. **Two-step sign-in for staff**, and a second person to approve large decisions.
3. HTTPS, with a real domain.
4. Schema migrations. The `.sql` files create a new database but cannot upgrade an existing one.
5. Metrics, and an alert when transfers stay PENDING for over an hour or the books do not balance.

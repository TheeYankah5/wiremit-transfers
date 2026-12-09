# How the wallet works

From the sender's phone to the money in somebody's hand. Everything outside Wiremit (EcoCash, banks, SMS, cards, Idswyft)
is a stand-in, so you can try all of it: see [the sandbox](#the-sandbox).

## Sending

The sender gives the other person's **name**, **phone number**, the **amount** in USD, the **currency** they should get,
and **how** they should get it. Before sending, the app looks up whose number it is, so that a wrong one is noticed.

They pay from their Wiremit wallet, or straight from EcoCash, OneMoney, InnBucks, O'mari or a bank. The brief's rules
apply: USD 10 to 1,000, and a fee of 3% (at least USD 2).

## Receiving

```mermaid
flowchart TD
    sent([Money is sent]) --> flagged{Flagged?}
    flagged -- yes --> admin[An admin looks]
    admin -- stop --> refund([Back to the sender])
    admin -- let it go --> how
    flagged -- no --> how{How do they get it?}
    how -- EcoCash, bank... --> rail[Sent there]
    rail -- it fails --> refund
    rail --> done([They have it])
    how -- cash --> code[SMS with a code]
    how -- Wiremit wallet --> account{Do they have Wiremit?}
    account -- yes, ID checked --> done
    account -- yes, ID not checked --> id
    account -- no --> invite[SMS: open an account,<br/>or go to an agent] 
    invite -- opens an account --> id{Check their ID}
    invite -- goes to an agent --> agent
    id -- in the app:<br/>photo and selfie --> done
    id -- at an agent --> done
    code --> agent[Agent checks ID and code]
    agent --> cash([Cash in hand])
```

| They have | What happens |
|---|---|
| Wiremit, and their ID is checked | The money is in their wallet at once. |
| Wiremit, but their ID is not checked | It waits. They check their ID in the app, or bring it to an agent. Then it arrives by itself. |
| No Wiremit | They get an SMS. Either they open an account with that phone number and check their ID, or they take their ID and the code in the SMS to an agent. The agent gives them cash, or opens an account for them. |

While it waits, the sender can cancel and gets everything back, fee included. Once it is on its way to EcoCash or a bank,
it is too late.

## Cash in and cash out

**Cash in.** The customer gives an agent cash. The agent's screen shows a **QR code** and a 12-digit code, to print. The
customer scans it in the app (*Add money*, *Cash, from an agent*) or types the code, and the money is in their wallet. It
works once. Until then the agent can take it back and return the cash.

**Cash out.** The customer tells the teller how much they want. The teller compares their ID with the account and types the
amount. A **one-time code** goes to the customer's phone, by SMS or WhatsApp, with the amount in it. They tell the teller the
code, and the teller hands over the cash. Without the code, nothing leaves the wallet.

Customers can also withdraw to their own EcoCash, bank and so on in the app, again with a code.

## Checking an ID

In the app: a photo of the ID, then a selfie while turning the head. Both go to [Idswyft](#using-a-real-idswyft), which
reads the ID, checks that the selfie is a live person, and compares the faces. Wiremit keeps the answer and what the ID says
(full name, ID number, date of birth, place of birth, village of origin, date of issue), encrypted. It never keeps the photos.
The customer sees these under *My details*. Staff can open them too, and each look is recorded.

| Answer | What happens |
|---|---|
| Passed | Checked. But if the name is not the account's, or the ID already has an account, a person looks. |
| Not sure, or Idswyft is down | An admin looks, or the customer brings their ID to an agent. |
| Failed | They can try again. |

## Who can do what

| | Customer | Teller | Admin |
|---|---|---|---|
| Send, receive, add and change money | yes | | |
| Virtual cards | once their ID is checked | | |
| Pay out cash, sell vouchers, take deposits, check IDs, open accounts, see customers' details | | yes | yes |
| Decide on flagged transfers and unsure ID checks | | | yes |
| Set limits, exchange rates and when to flag | | | yes |
| Freeze customers and colleagues, add colleagues, read the log | | | yes |

A transfer is flagged when it is large, when somebody sends many in an hour, or when the name does not match the account.

## Where the money is

Every cent is in a double-entry ledger ([db/wallet.sql](../db/wallet.sql)). Each movement takes from some accounts exactly
what it gives to others, so in every currency all accounts always add up to zero. The admin's overview checks this.

Sending USD 100 to somebody who gets rand:

| When | Account | USD | ZAR |
|---|---|---|---|
| Sent | Tariro | -103.00 | |
| | Set aside | +103.00 | |
| Received | Set aside | -103.00 | |
| | Wiremit's fees | +3.00 | |
| | Wiremit's currency exchange | +100.00 | -1,694.20 |
| | Rumbi | | +1,694.20 |

The database books the second half itself when the transfer becomes PAID, and gives the money back when it becomes FAILED
or CANCELLED. That holds even when somebody uses the brief's API to cancel.

## Virtual cards

A card spends from the owner's dollar wallet, up to its own monthly limit. Each time it is used, the card company asks
Wiremit, with a signed message, and Wiremit says yes or no. The owner sees the number, expiry date and CVV when the card is
made, and later with their password. Wiremit does not keep them: they stay with the card company.

## The sandbox

How a number ends decides what happens:

| Number ends in | EcoCash, OneMoney, InnBucks, O'mari or bank |
|---|---|
| 00 | refuses |
| 99 | never answers |
| anything else | works |

To make the next ID check fail or need a person: `POST /sandbox/idswyft/next-result`, in
[the sandbox's Swagger](http://localhost:8088/sandbox/docs).

## Using a real Idswyft

Put its address and key in `.env`, then run `make up`. Nothing else changes: the sandbox has the same calls.

```sh
IDSWYFT_BASE_URL=https://your-idswyft-server
IDSWYFT_API_KEY=...
```

`make idswyft-check` says whether it worked.

## Security

- **Rate limits:** nginx per IP address, then Redis per action (10 new transfers a minute, 5 sign-in attempts a minute).
- **Money:** services move it only through one database function, which refuses anything that does not balance.
- **Sign-in:** slow password hashes, hashed sessions, and cookies that scripts and other sites cannot use.
- **Privacy:** ID photos, selfies and card numbers are never stored. What an ID says is encrypted.
- **Withdrawals:** always need a one-time code from the customer's own phone.
- **Network:** only nginx can be reached. PostgreSQL and Redis are on a network with no way out.
- **Database:** each service has its own login. The API's cannot delete anything or change an amount.
- **Containers:** no root, read-only disk, no Linux privileges.
- **Secrets:** only in `.env`, which is not committed. CI scans the whole history for leaks.

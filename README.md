# VeliraPay for Python

[![Tests](https://github.com/VeliraPay/velirapay-python/actions/workflows/tests.yml/badge.svg)](https://github.com/VeliraPay/velirapay-python/actions/workflows/tests.yml)
[![Latest version](https://img.shields.io/pypi/v/velirapay)](https://pypi.org/project/velirapay/)
[![License](https://img.shields.io/github/license/VeliraPay/velirapay-python)](https://github.com/VeliraPay/velirapay-python/blob/main/LICENSE)

The official Python library for [VeliraPay](https://velirapay.com), the crypto payment processor. It covers the whole v1 API: the coins on offer, charges, invoices, payment links, coupons, payouts and payout addresses, events, webhook endpoints, your account and its payment settings, the overview, the activity log, API keys, members and invitations, and paying for Pro. It also verifies the webhooks VeliraPay sends you. It is fully typed and has no dependencies.

- [Requirements](#requirements)
- [Installation](#installation)
- [Charging a customer](#charging-a-customer)
- [Which one to use](#which-one-to-use)
- [Supported coins](#supported-coins)
- [Charges](#charges)
- [Invoices](#invoices)
- [Payment links](#payment-links)
- [Coupons](#coupons)
- [Payouts](#payouts)
- [Events](#events)
- [Webhooks](#webhooks)
- [Webhook endpoints](#webhook-endpoints)
- [Your account](#your-account)
- [What the client covers](#what-the-client-covers)
- [Lists and pagination](#lists-and-pagination)
- [Constants](#constants)
- [Errors](#errors)
- [Retries and idempotency](#retries-and-idempotency)
- [Test mode](#test-mode)
- [Configuration](#configuration)
- [Testing your integration](#testing-your-integration)

The full API reference is at [velirapay.com/docs](https://velirapay.com/docs).

## Requirements

Python 3.11 or later. The library uses the standard library alone.

## Installation

```bash
pip install velirapay
```

## Charging a customer

Create an API key in the dashboard under **Developers → API keys**. Keep it on your server: anyone holding it can create charges and read your payments.

To charge a customer, create a charge with what you already know about them, and send them to its checkout page. With Flask:

```python
import os

from flask import Flask, redirect
from flask.typing import ResponseReturnValue
from velirapay import VeliraPayClient

app = Flask(__name__)
velirapay = VeliraPayClient(os.environ["VELIRAPAY_API_KEY"])


@app.post("/orders/1042/pay")
def pay() -> ResponseReturnValue:
    charge = velirapay.charges.create(
        {
            "amount": "49.90",
            "currency": "EUR",
            "asset": "BTC",
            "customer": {"email": "ada@example.com", "name": "Ada Lovelace"},
            "metadata": {"order_id": "1042"},
            "success_url": "https://example.com/orders/1042",
        },
        idempotency_key="order-1042-attempt-1",
    )

    assert charge.checkout_url is not None

    return redirect(charge.checkout_url, code=303)
```

They pay there, and VeliraPay tells your server about it with a [webhook](#webhooks). The exchange rate is locked when the charge is created, and the customer has 30 minutes to pay. The idempotency key makes the call safe to retry: use a new one for a new attempt, such as a charge replacing one that expired ([Retries and idempotency](#retries-and-idempotency)).

Parameters are a dict under the names the API gives them, as the [API reference](https://velirapay.com/docs) lists them. A key you leave out is not sent and a key set to `None` is sent as `null`, which is how a field is cleared; that difference is why they are not keyword arguments, and so is `from`, a Python keyword the activity log filters by. They are typed (`ChargeCreateParams` and so on), so your editor and type checker know every key. [Enum members](#constants) such as `Asset.BTC` can stand in for their values, and a `datetime`, a `date` or a `Decimal` is sent the way the API expects: a `datetime` in UTC, one without a time zone being taken as UTC already. What you read can go back as it is: a link's `custom_fields`, an address such as `charge.customer.address`, or the account's `checkout`, `invoices` and `business`.

Objects come back with typed attributes: `charge.checkout_url`, `charge.asset_amount`, `charge.customer.ip_address`. Amounts are always strings, such as `"49.90"`, never floats, so no precision is lost; `Decimal(charge.asset_amount)` does arithmetic with them. Times are `datetime` objects in UTC, and a day such as `invoice.due_at` is a `date`. `checkout_url` is typed `str | None` because the charges in webhooks leave it out; a charge the API answers with always has one, which the `assert` tells your type checker.

Pass amounts as strings or `Decimal`s to keep their exact value. Strings go through unchanged. For a `Decimal`, the client drops trailing zeros beyond the field's limit, so a charge price of `Decimal("49.90") * Decimal("1.20")` goes out as `"59.88"`. Round any extra significant digits yourself before sending. The client rounds floats below `1e12` to 14 significant digits and writes them without exponents, so `0.00005` goes out as `"0.00005"` and `0.1 + 0.2` as `"0.3"`. From `1e12` it keeps the digits needed to represent the float.

Each group of endpoints is an attribute of the client, such as `velirapay.charges`, and answers with an object such as a `Charge`. `get("field")` reads an attribute this version of the library does not know yet, and `to_dict()` gives the object as the API sent it, such as to store it.

## Which one to use

| When | Use | |
| --- | --- | --- |
| You are asking one customer for one payment | A [charge](#charges) | The default. It has one checkout page for that one payment, with the rate locked for 30 minutes. |
| The customer should choose the coin, or pays later | An [invoice](#invoices) | It has no 30-minute timer but can close on a date you choose, can be itemised, emailed and reminded, and lets them pick the coin on its page. |
| Many customers pay through the same public page | A [payment link](#payment-links), created once | A product sold again and again, a tip jar, a link on your site. |

Do not create a new payment link for each customer or each order.

A charge needs its coin up front, because its exchange rate, amount and deposit address depend on it. Ask the customer on your own page, and offer them the coins from [`velirapay.assets.list()`](#supported-coins).

## Supported coins

`assets.list()` gives the coins that can be paid in the key's mode, whether your account takes each, and the lowest price a charge in each can have.

```python
from velirapay import Currency

coins = velirapay.assets.list({"currency": Currency.EUR})

for coin in coins:
    coin.id                 # "USDT": what to pass as asset, and coin.asset() is the Asset member
    coin.name               # "Tether USD"
    coin.network            # "Ethereum (ERC-20)", the network the customer has to send it on
    coin.accepted           # whether your account takes it, which needs a payout address for that network
    coin.minimum_amount     # "10", in the coin, or None when it has no minimum of its own
    coin.minimum_price      # "8.71", the lowest price in EUR right now
    coin.exchange_rate      # "0.8709"
    coin.confirmation_wait  # "about a minute"
    coin.network_surcharge  # None, or what a charge in it asks on top of the price, in the coin

coins.currencies  # ["USD", "EUR", "GBP", "CAD", "AUD", "CHF", "TRY"], the currencies prices can be asked in
```

Without `currency`, prices are in your account's default currency. The list is not paged.

No charge, payment link or invoice asks for less than the lowest price of its currency, about half a dollar: 0.50 in USD, EUR, GBP and CHF, 0.70 in CAD, 0.80 in AUD and 25.00 in TRY. A few coins start higher: USDT and USDC on Ethereum start where the gas of paying one out stays within the limit on network costs, at today's gas price and never above 10 of the token. A coin's minimum is in the coin, so `minimum_price` moves a little with the market: leave some room. `charges.create()` raises a `ValidationError` on `amount` below the lowest price, and on `asset` below a coin's minimum.

A coin with a `network_surcharge`, such as USDT on Tron, asks the customer for that much more than the price, to pay for passing the payment on, so tell them before they choose it. VeliraPay keeps it: it is not part of your payout, and no refund can include it. A charge in such a coin counts it in `asset_amount` and gives it again as `charge.network_surcharge`. A processing fee the customer pays is counted in `asset_amount` the same way, given again as `charge.processing_surcharge` ([Charges](#charges)), and no refund can include it either.

## Charges

A charge is how you ask a customer for a payment, in one coin. The exchange rate is locked when it is created, and the customer has 30 minutes to pay.

```python
from datetime import date

from velirapay import Asset, ChargeStatus, Currency

# For an amount you set, with whatever you already know.
charge = velirapay.charges.create(
    {
        "amount": "150.00",
        "currency": Currency.USD,
        "asset": Asset.USDC,  # USD Coin on Ethereum
        "description": "Pro plan, 1 year",
        "metadata": {"order_id": "1042"},
        "customer": {"email": "ada@example.com", "name": "Ada Lovelace"},
        "custom_fields": [{"label": "Company", "value": "Analytical Engines"}],  # shown with the charge in the dashboard
        "success_url": "https://example.com/orders/1042",  # a button back once they have paid
        "cancel_url": "https://example.com/cart",  # a link back from the checkout
        "success_message": "Thank you, your licence is on its way.",  # on the page and in the receipt
        # "send_email": True,  # In test mode, use an account member's email.
    }
)

# For one of your payment links: the currency comes from the link, and so does the price when it is fixed.
charge = velirapay.charges.create({"payment_link": "p4n8r2t6y1ua", "asset": Asset.ETH})

# With one of your coupons: fiat_amount is the lower price, and discount_amount what the coupon took off.
charge = velirapay.charges.create(
    {
        "payment_link": "p4n8r2t6y1ua",
        "asset": Asset.ETH,
        "coupon": "SPRING10",
        "customer": {"email": "ada@example.com"},  # required for a once-per-customer coupon
    }
)
charge.coupon           # "SPRING10"
charge.discount_amount  # "15.00"

charge = velirapay.charges.retrieve("k3v9x2m7q8wz")

charge.status           # "pending", "underpaid", "paid", "expired" or "canceled"
charge.is_paid()
charge.asset_amount     # "0.0025", what the customer has to send
charge.received_amount  # what arrived so far
charge.deposit_address
charge.transactions     # the transfers seen, as Transaction objects
charge.metadata         # {"order_id": "1042"}

paid = velirapay.charges.list({"status": ChargeStatus.PAID})
hers = velirapay.charges.list({"search": "ada@example.com", "created_from": date(2026, 10, 1), "asset": Asset.BTC})

# Optional actions on a pending charge. Use an account member's email in test mode.
# velirapay.charges.send("k3v9x2m7q8wz")

# Only while the charge is pending and no transfer to it has been seen.
# velirapay.charges.cancel("k3v9x2m7q8wz")
```

`send()` needs a customer email and only works while the charge is pending, or it raises a `ConflictError`. Creating a charge with `send_email` but no customer email raises a `ValidationError` on `customer_email` and creates nothing. A charge can be emailed once every 10 minutes, and the emails count towards the limits under [Invoices](#invoices). In test mode, charge emails can only go to members of your account.

If `payment_request_queued` is `False`, the charge was created but the queue rejected the payment email. Share the checkout URL or retry `send()` with the same charge ID. Queue acceptance does not confirm inbox delivery.

`asset` takes an `Asset` member or its value, such as `"BTC"`. The enum lists every coin the API knows, but not all of them can be paid in at any given time: a coin is only offered while VeliraPay can also pay it out, and a network can be switched off. `account.accepted_assets` lists the coins your account takes right now ([Your account](#your-account)); a charge in any other coin raises a `ValidationError`. The coins of BNB Chain, Base, Arbitrum One, Polygon and Zcash can only be used with a live key.

`charge.processing_terms` holds the terms fixed when the charge was quoted, as a `ProcessingTerms`: `percent`, the processing fee in percent of what is paid, leaving out any network surcharge, such as `"1.75"`, and `max_forwarding_percent`, the most passing the payment on to you may cost, in percent of your share after the fee, an `int` such as `10`. It is `None` for older charges and for VeliraPay's own billing.

You pay the processing fee unless you say otherwise: it is taken from what arrives, at the rate in `processing_terms`. Pass `processing_fee_paid_by` as `FeePayer.CUSTOMER` (or `"customer"`), or set it on a payment link, an invoice or your account's checkout (`account.update({"checkout": {"processing_fee_paid_by": FeePayer.CUSTOMER}})`), to have the customer pay it on top of the price: the charge then asks for the smallest amount that leaves you the whole price once the fee is taken, counts the difference in `asset_amount` and gives it again as `charge.processing_surcharge`, and `fiat_amount` stays your price. Left out or `None`, the payment link's choice or else your account's default applies. `charge.processing_fee_paid_by` says who pays it on that charge, `"merchant"` or `"customer"`, fixed when the charge was made, and `processing_surcharge` is `None` while you pay it.

```python
from velirapay import FeePayer

charge = velirapay.charges.create(
    {"amount": "150.00", "currency": "USD", "asset": "BTC", "processing_fee_paid_by": FeePayer.CUSTOMER}
)

charge.processing_fee_paid_by  # "customer"
charge.fiat_amount             # "150.00", still your price
charge.processing_surcharge    # what of asset_amount the fee adds on top, in the coin
```

`metadata` holds up to 20 keys of at most 40 characters each. Values are strings, numbers, booleans or `None`, and a string is at most 500 characters.

The accounts of one owner can create 300 charges in each mode within 30 minutes, through the API, the MCP server and the dashboard together, and 30 until one of them has been paid in live mode. Canceled charges count, paid live ones do not, and payments customers start on the hosted checkout are not counted. Past that, `create()` raises a `RateLimitError` whose `retry_after()` says how many seconds to wait.

### Customer details

`charge.customer` holds what is known about who pays, to help you spot fraud before you ship anything. When the customer starts the payment on the hosted checkout, VeliraPay records the IP address and browser they did it from. A charge you create from your server comes from your server rather than the customer, so pass what you know:

```python
charge = velirapay.charges.create(
    {
        "amount": "150.00",
        "currency": "USD",
        "asset": "BTC",
        "customer": {
            "email": "ada@example.com",
            "name": "Ada Lovelace",
            "ip_address": "203.0.113.7",  # the customer's, from their request to your server
            "user_agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6) AppleWebKit/605.1.15",
            "reference": "cus_1042",  # your own id for the customer
            "phone": "+44 20 7946 0958",
            "country": "GB",  # ISO 3166 two-letter code
            "metadata": {"orders": 7},  # the same limits as the charge's metadata
        },
    }
)

charge.customer.ip_address  # "203.0.113.7"
charge.customer.user_agent
charge.customer.country     # "GB"
charge.customer.metadata    # {"orders": 7}
```

Every field is optional, and any other key is refused with a `ValidationError`. The older `customer_email` parameter still works.

To keep a customer's billing details, pass `business_name`, `tax_id` and an `address` with any of `line1`, `line2`, `city`, `postal_code`, `state` and `country`; `country`, an ISO 3166 two-letter code, is required whenever another part of the address is given. They come back as `charge.customer.business_name`, `charge.customer.tax_id` and `charge.customer.address` (`None` when none was given, otherwise an `Address` whose parts are `None` when left out). A European VAT number comes back in capitals with no separators and its country prefix, such as `"DE123456789"`, and `state` is a code such as `"TX"` where the country's list knows it. A payment link takes `"collect_billing_details": True` to ask the customer for them at checkout, and an invoice takes `customer_business_name`, `customer_tax_id`, `customer_address` and `collect_billing_details`, read back as `invoice.customer_business_name`, `customer_tax_id`, `customer_address` and `collect_billing_details`.

The customer also comes back with what VeliraPay works out from the IP address, which you cannot send: `ip_country`, the country the hosted checkout placed it in, as an ISO 3166 two-letter code or `"T1"` for Tor (`None` for a charge created through the API), and `ip_asn` and `ip_network`, the number of the network it belongs to and who runs it, such as `24940` and `"Hetzner Online GmbH"`. A customer on a hosting company's network is often a bot or someone hiding behind a server, and a country that differs from the one they gave is worth a second look.

### Short and late payments

A customer who sends less than a charge asks for leaves it `underpaid`, announced with `charge.underpaid`. One who pays after the rate lock ran out, to an expired or canceled charge or as a top-up to an underpaid one, makes a late payment, announced with `charge.late_payment`. Both wait for you to decide; a late payment on top of a paid charge is counted on its own.

```python
# Settle an underpaid charge, or a late payment on an expired or canceled one, for what arrived and confirmed.
velirapay.charges.accept("k3v9x2m7q8wz")

# Record a refund you sent from your own wallet, in the charge's coin.
velirapay.charges.record_refund("k3v9x2m7q8wz", {"amount": "0.0005", "txid": "7d1c5e9a…", "reason": "Returned item"})
```

`accept()` raises a `ConflictError` while a payment to an underpaid charge is still confirming, and for a charge that is neither underpaid nor late. VeliraPay never sends money back on its own: `record_refund()` records a refund you made yourself, and tells the customer by email when the charge has their address. An underpaid charge or a late payment has to be accepted before it can be refunded, and neither the network surcharge nor a processing fee the customer paid ever can be.

TRX and USDT on Tron (`USDT_TRON`) share deposit addresses. When a charge in one of them closes, expired or canceled, with nothing of its own coin while the other arrived at its address, VeliraPay quotes it again in the coin that arrived: `asset`, `asset_amount`, `exchange_rate` and `network_surcharge` then describe that coin, `fiat_amount` stays the same, and `charge.switched_from` keeps the first quote as an `OriginalQuote`. The transfer waits as a late payment, announced with `charge.late_payment`, for you to accept, and `charge.paid` and what follows it are in the new coin. A charge switches at most once, and `switched_from` is `None` for every other charge, so read the coin from each charge you get rather than remembering the one you created it with.

```python
charge = velirapay.charges.retrieve("k3v9x2m7q8wz")
first = charge.switched_from

if first is not None:
    first.asset          # "TRX", the coin the charge first asked for
    first.asset_amount   # "36.633334"
    first.exchange_rate  # "0.3"
    first.switched_at    # when it was quoted again
    charge.asset         # "USDT_TRON", the coin that arrived
```

### Refunds

`record_refund()` writes down a refund you already sent. A refund request does the rest: it sets the amount aside, so nothing can refund it twice, asks the customer for their address unless you give it, follows the transfer you send from your own wallet once you give its hash with `mark_refund_sent()`, and records the refund once it has its confirmations, with `charge.refunded` and the customer's email. Until you give a hash, a transfer that fits the refund is only shown, as `detected_txid`, since others may pay that address too: pass it to `mark_refund_sent()` to say it is yours. VeliraPay never sends it for you.

```python
# The link to give the address is emailed when the charge has the customer's email, and is address_url either way.
refund = velirapay.charges.start_refund(
    "k3v9x2m7q8wz", {"amount": "0.0005", "reason": "Order canceled"}, idempotency_key="refund-1042-1"
)

refund.status       # "awaiting_address"
refund.address_url  # the page the customer gives the address on, for 14 days

# Or give the address the customer told you some other way, then send the refund and give its hash.
velirapay.charges.set_refund_address("k3v9x2m7q8wz", refund.id, {"address": "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"})
velirapay.charges.mark_refund_sent("k3v9x2m7q8wz", refund.id, {"txid": "b6f6991d…"})

for started in velirapay.charges.refund_requests("k3v9x2m7q8wz"):
    started.status  # a RefundRequestStatus value

recorded = velirapay.charges.retrieve_refund_request("k3v9x2m7q8wz", refund.id).refund

if recorded is not None:
    recorded.number           # "CN-0007", its credit note
    recorded.fiat_amount      # what it is worth in the charge's currency, at the charge's rate
    recorded.credit_note_url  # the printable credit note, which the customer can open too
```

A refund request is `awaiting_address` until the customer gives the address, `awaiting_transfer` until you send the refund and give its hash, `confirming` while the chain confirms it, then `refunded`; or `canceled`, by `cancel_refund()`, which frees what it set aside, or `expired` when the customer never gave the address. `is_open()` is true while it still sets money aside. `resend_refund_link()` emails the customer the link again, at most once every 10 minutes, and it then works for another 14 days. Only the newest transfers to the customer's address are read, and a Monero transfer cannot be seen at all, so `complete_refund()` records the refund on your word, with its `txid` when you have one, and its `confirmed_on_chain_at` is then `None`.

A call the refund request no longer takes, such as giving an address twice or cancelling a refund already recorded, raises a `ConflictError`, and an amount over what can still be refunded, an address that is not on the charge's network and mode, or a hash that already stands for a payment, a payout or another refund a `ValidationError` naming the field. Refund requests need `charges:refund`, reads included, since whoever has `address_url` can say where the money goes, and changes to them are limited to 10 a minute.

## Invoices

An invoice is a bill with a hosted page, where the customer pays in the coin of their choice. Use it for a bill to pay later, or when the customer should choose the coin.

```python
from datetime import date, timedelta

invoice = velirapay.invoices.create(
    {
        "customer_name": "Grace Hopper",  # a name, an email or both
        "customer_email": "grace@example.com",  # needed to email it
        "currency": "USD",
        "items": [
            {"description": "Consulting", "quantity": "10", "unit_amount": "100.00"},
            {"description": "Hosting", "quantity": "1", "unit_amount": "250.00"},
        ],
        "due_at": date.today() + timedelta(days=14),
        "expires_at": date.today() + timedelta(days=30),  # a day ends at 23:59:59 UTC
        "success_url": "https://example.com/orders/1042",
        "success_message": "Thank you, your licence is on its way.",  # on the page and in the receipt
        # "send_email": True,  # In test mode, use an account member's email.
    }
)

invoice.number      # "INV-0042"
invoice.hosted_url  # the page where the customer pays

# Optional actions on an open invoice. Choose one.
# velirapay.invoices.send(invoice.id)
# velirapay.invoices.void(invoice.id)

overdue = velirapay.invoices.list({"overdue": True})
hers = velirapay.invoices.list({"search": "grace@example.com"})
```

Pass `amount` instead of `items` to bill a single total. Either way the invoice comes to at least the lowest price of its currency, though its items may each cost less.

Each item can carry a `tax_rate`, in percent from 0 to 100, and an itemised invoice a `discount_percent` or a `discount_amount`, taken off the items before tax; a discount with `amount` rather than items, or both discounts together, raises a `ValidationError`. The invoice is then for the items less the discount plus the tax, and reads back its `subtotal`, `discount`, `discount_percent` and `tax`, and each item its `tax_rate`, all `None` for an invoice without them:

```python
invoice = velirapay.invoices.create(
    {
        "customer_email": "grace@example.com",
        "currency": "USD",
        "items": [
            {"description": "Consulting", "quantity": "10", "unit_amount": "100.00", "tax_rate": "20"},
            {"description": "Hosting", "quantity": "2.5", "unit_amount": "100.00"},
        ],
        "discount_percent": "10",
    }
)

invoice.subtotal  # "1250.00"
invoice.discount  # "125.00"
invoice.tax       # "180.00", 20% of the consulting after its share of the discount
invoice.amount    # "1305.00", what the customer is charged
```

An invoice names its customer by `customer_name`, `customer_email` or both. A name alone, such as the buyer's username on your site, is enough, and `customer_email` then reads back as `None`, as `customer_name` does for an email alone. Leaving out both raises a `ValidationError` on `customer_name` and creates nothing. Without a `customer_email` an invoice cannot be emailed: `create()` with `send_email` raises a `ValidationError` on `customer_email` and creates nothing, and `send()` raises the same.

`expires_at`, a `datetime`, a `date` or an ISO 8601 string, is when the invoice stops taking new payments; without it, the invoice stays open until it is paid or voided. A payment the customer already started can still be finished in its coin, but `send()` raises a `ConflictError` once the invoice has expired. An invoice still unpaid once it has closed, with no payment under way, is voided on its own: its `status` becomes `"void"`, `voided_at` is set and `invoice.voided` is sent. `success_message` is what the customer is told once they have paid; left out, your account's own message applies. `processing_fee_paid_by`, `"customer"` or `"merchant"`, says who pays the processing fee once the customer picks a coin, the customer having it added on top of the total ([Charges](#charges)); `None`, as `invoice.processing_fee_paid_by` reads when it was not set, follows your account's default as it is when the customer pays.

VeliraPay can accept an email request while the queue is unavailable and retry it automatically. `invoice.sent_at` stays `None` until the first non-reminder email enters the queue. A reminder also triggers `invoice.sent` but leaves that timestamp unchanged. While a retry is pending, another send returns HTTP 429 with `Retry-After`. Check the invoice's email status in the dashboard before resending.

An invoice can be emailed once every 10 minutes, and an account can send 100 emails to customers an hour, 10 until one of its owner's accounts has been paid in live mode: invoices, charges emailed to their customers and refund notices together, shared with the other accounts its owner owns. Past either limit, `send()` raises a `RateLimitError` whose `retry_after()` says how many seconds to wait, and `create()` with `send_email` raises it and creates nothing. In test mode, invoices are only emailed to members of your account: anyone else is refused with a `ValidationError` on `customer_email`, by `send()` as by `create()` with `send_email`.

## Payment links

A payment link is one reusable public checkout page, for a fixed price or one the customer chooses, opened by many customers who each pick their own coin. Create it once and share it. To charge one customer, [create a charge](#charges) instead.

```python
from velirapay import Asset, PaymentLinkStatus, PricingType, QuestionType

link = velirapay.payment_links.create(
    {
        "title": "Pro plan",
        "pricing_type": PricingType.FIXED,
        "amount": "150.00",
        "currency": "EUR",
        "accepted_assets": [Asset.BTC, Asset.ETH, Asset.USDC],  # None accepts every coin the account takes
        "success_url": "https://example.com/thanks",
        "custom_fields": [
            {"label": "Company"},  # short text, optional
            {"label": "Seats", "type": QuestionType.NUMBER, "required": True, "min": "1", "max": "50"},
            {"label": "Billing", "type": QuestionType.SELECT, "options": ["Monthly", "Yearly"]},
        ],
    }
)

link.checkout_url  # "https://velirapay.com/pay/…"

tip_jar = velirapay.payment_links.create(
    {
        "title": "Tip jar",
        "pricing_type": PricingType.OPEN,
        "currency": "USD",
        "suggested_amounts": ["5.00", "10.00", "25.00"],
        "min_amount": "1.00",
    }
)

velirapay.payment_links.update(link.id, {"title": "Pro plan (yearly)"})
velirapay.payment_links.archive(link.id)  # stops taking payments
velirapay.payment_links.restore(link.id)

existing = velirapay.payment_links.list({"status": PaymentLinkStatus.ACTIVE, "search": "Pro plan"})
```

A link asks up to ten questions. Each needs only its `label`; `type` is a `QuestionType` member or its value (short or long text, number, email, phone, link, date, dropdown, checkbox or country) and is short text when left out. A question can also have a `placeholder`, a `help` line, a dropdown's `options`, bounds as strings in `min` and `max` (lengths for text, values for a number, `YYYY-MM-DD` for a date) and, for short text, a regular expression in `pattern` that the whole answer has to match, with `pattern_hint` shown when it does not. `link.custom_fields` reads every setting back as `CheckoutQuestion`s, `None` where a question does not use it. An update replaces every question, so send the ones to keep along with a new one: `update(link.id, {"custom_fields": [*link.custom_fields, {"label": "Gift note"}]})`. The answers land on the charge as `charge.custom_fields`, each a `CustomFieldAnswer` with its `label`, its `value`, always a string (a ticked checkbox is `"yes"`, a phone number E.164, a country its two-letter code), and the question's `type`.

`processing_fee_paid_by`, `"customer"` or `"merchant"`, says who pays the processing fee on the link's payments, the customer having it added on top of the price ([Charges](#charges)). `None`, as `link.processing_fee_paid_by` reads when it was not set, follows your account's default as it is when each customer pays, and `update(link.id, {"processing_fee_paid_by": None})` puts a link back on it.

## Coupons

A coupon takes a percentage or a fixed amount off a payment. Customers type its code on the hosted checkout of a payment link, you add it to the link's URL so it is already applied (`https://velirapay.com/pay/p4n8r2t6y1ua?coupon=SPRING10`), or you pass it as `coupon` when you [create a charge](#charges).

```python
from datetime import date, timedelta

coupon = velirapay.coupons.create(
    {
        "code": "SPRING10",  # 3 to 32 letters, digits, dashes or underscores, stored in capitals
        "percent_off": "10",  # or "amount_off": "5.00" with a "currency"
        "max_redemptions": 100,  # an open charge holds a use until it is paid, expires or is canceled
        "once_per_customer": True,  # the customer's email is then required to use it
        "payment_links": ["p4n8r2t6y1ua"],  # empty for every link, and charges made without one
        "expires_at": date.today() + timedelta(days=30),  # a day ends at 23:59:59 UTC
    }
)

coupon.id              # "SPRING10": the code is the id, and is matched in any case
coupon.times_redeemed  # how many paid charges used it

velirapay.coupons.update("SPRING10", {"active": False})  # pause it
velirapay.coupons.delete("SPRING10")  # charges that used it keep its code and their discount

found = velirapay.coupons.list({"search": "spring"})
```

`currency` is required with `amount_off` or `min_amount`, and the coupon then only works on payments in that currency. Once a coupon exists, its code, discount, currency and `min_amount` cannot change: `update()` takes `max_redemptions`, `once_per_customer`, `payment_links` (which replaces the whole list), `active` and `expires_at`.

A coupon that cannot be used raises a `ValidationError` on `coupon` from `charges.create()`, saying why: it does not exist in this mode, is paused, has expired, is limited to other links, is for another currency, needs a higher price, would leave nothing to pay or is used up, or it is once per customer and the charge has no customer email or that customer already used it.

## Payouts

Every paid charge has one payout: what came in, what was kept, what you are owed, what actually landed and the transaction that carried it. These only read: payouts go out on their own, and nothing here can raise, redirect or reverse one.

```python
from velirapay import Asset, PayoutStatus

payout = velirapay.payouts.retrieve("k3v9x2m7q8wz")  # by the charge's id; a NotFoundError until it is paid

payout.status         # "pending", "sending", "sent", "failed" or "manual"
payout.is_sent()      # confirmed: the money is in your wallet
payout.gross_amount   # what the customer paid
payout.fee_amount     # what was kept
payout.net_amount     # what you are owed, before the chain's own fee
payout.network_fee    # what the chain charged
payout.sent_amount    # what therefore reached you
payout.payout_txid    # the transaction, and payout.explorer_url its page on a block explorer
payout.last_error     # why the last try did not work, or why it is held
payout.next_attempt_at

failed = velirapay.payouts.list({"status": PayoutStatus.FAILED})
tether = velirapay.payouts.list({"asset": Asset.USDT, "search": "0x9a4f"})  # a charge id or a transaction hash

summary = velirapay.payouts.summary()

for row in summary:
    row.asset                # one row per coin you have been paid in
    row.paid_out_amount      # what has reached you
    row.in_flight_amount     # what is on its way
    row.owed_amount          # what has not left yet
    row.fee_amount
    row.waiting_for_address  # how many payouts wait for you to give an address

summary.mode  # "live" or "test"
```

Under the processing terms charges carry (`charge.processing_terms`), your share pays the network costs of forwarding it. When a payout's exact cost is not known as it goes out, such as one in ETH or in TRX, an estimate is set aside from your share first, and `payout.merchant_network_reserve` follows it as a `NetworkReserve`, in the payout's coin:

```python
payout = velirapay.payouts.retrieve("k3v9x2m7q8wz")
reserve = payout.merchant_network_reserve

if reserve is not None:
    reserve.reserved         # what was set aside at first
    reserve.payout_cost      # what forwarding cost, from its receipt, or None until it is known
    reserve.sweep_budget     # what of it was set aside for moving VeliraPay's fee to its cold wallet
    reserve.sweep_cost       # what that cost, or None until every receipt is known
    reserve.sweep_available  # what is left of the sweep budget
    reserve.held             # what is still held for you, counted conservatively while costs are open
    reserve.residual         # what went unused once every cost is known, or None until then
```

It is not sent back: VeliraPay keeps it as part of the payout's network cost, as the [settlement terms](https://velirapay.com/docs/settlement) say. `merchant_network_reserve` is `None` when the payout has no recorded reserve. Payout webhooks carry it too, with the same amounts.

### Payout addresses

Payouts go to one address per network family rather than per coin: one Ethereum-style address (`evm`) takes ETH, USDT and USDC on Ethereum, and BNB Chain, Base, Arbitrum One and Polygon each have their own, so nobody is paid on a chain they did not choose. A payout in a coin whose family has no address waits for one, and is never lost.

```python
from velirapay import AddressNetwork

addresses = velirapay.payout_addresses.list()  # needs payout_addresses:read

for address in addresses:
    address.network             # "bitcoin", "evm", …: an AddressNetwork value
    address.address             # None while there is none: payouts in its coins wait for one
    address.assets              # the coins on offer on that network
    address.payouts_held_until  # until when payouts to a newly saved address wait

addresses.api_payout_address_changes  # whether an owner lets API keys and AI apps change them

velirapay.payout_addresses.update(AddressNetwork.BITCOIN, {"address": "bc1q…"})
velirapay.payout_addresses.delete(AddressNetwork.SOLANA)
```

`list()` answers with a `PayoutAddressList`: a list with one entry per family on offer in the key's mode, which also has `mode` and `api_payout_address_changes`. Changing an address needs the sensitive `payout_addresses:write` permission and an owner switching on "Let API keys and AI apps change payout addresses" under Payment settings; until then `update()` and `delete()` raise a `PermissionDeniedError` saying so. Owners and admins are emailed about every change, and once the account has been paid out, payouts to a new address wait 48 hours.

## Events

Every change to a charge or an invoice is recorded as an event, such as `charge.paid` or `invoice.viewed`. Webhooks carry the same events.

```python
from velirapay import EventType

events = velirapay.events.list({"charge": "k3v9x2m7q8wz"})
payments = velirapay.events.list({"type": EventType.CHARGE_PAYMENT_DETECTED})

event = velirapay.events.retrieve("9b1f7a3e-2c4d-4e8f-a6b0-1d2c3e4f5a6b")
event.is_type(EventType.CHARGE_PAID)
event.details  # what was recorded, such as the amount and txid of a payment or a refund
event.charge   # the charge as it stood when the event happened, without its timeline
```

## Webhooks

Add an endpoint in the dashboard under **Developers → Webhooks**, or [with the API](#webhook-endpoints), and keep its signing secret (`whsec_…`). Each delivery is a POST with a JSON body and these headers:

| Header | |
| --- | --- |
| `X-VeliraPay-Signature` | `t={timestamp},v1={signature}` |
| `X-VeliraPay-Event` | The event type, such as `charge.paid` |
| `X-VeliraPay-Delivery` | The delivery's id |

`Webhook.construct_event()` checks a delivery's signature and parses it. Pass it the **raw** body: a body parsed and encoded again no longer matches its signature. With Flask:

```python
import os

from flask import Flask, request
from flask.typing import ResponseReturnValue
from velirapay import EventType, InvalidArgumentError, SignatureVerificationError, Webhook

app = Flask(__name__)


@app.post("/webhooks/velirapay")
def velirapay_webhook() -> ResponseReturnValue:
    try:
        event = Webhook.construct_event(
            request.get_data(),
            request.headers.get(Webhook.SIGNATURE_HEADER),
            os.environ["VELIRAPAY_WEBHOOK_SECRET"],
        )
    except (SignatureVerificationError, InvalidArgumentError):
        return "", 400

    # Sent when the endpoint is added or moved: it receives nothing else until it answers.
    if event.is_verification():
        challenge = event.challenge_response()
        if challenge is None:
            return "", 400
        return challenge, 200, {"Content-Type": "application/json"}

    if event.test or not event.is_live_mode():
        return "", 204

    # The same event can arrive more than once: remember this key, and skip the events you have handled.
    key = event.event_id or event.id

    if event.is_type(EventType.CHARGE_PAID) and event.charge is not None:
        # None for a charge made without one, such as through a payment link.
        order_id = event.charge.metadata.get("order_id")

        # A test-mode payment moved no real money: never ship anything for it.
        if event.is_live_mode() and order_id is not None:
            if event.charge.accepted_at is not None:
                ...  # You accepted a short or late payment as paid, perhaps only to refund it: hold the order for a person to decide.
            else:
                ...  # Fulfil the order.

    return "Add durable event handling before accepting payments.", 503
```

These receivers answer challenges and skip dashboard samples and test-mode events. They return 503 for live events until you check the expected charge, amount and currency and safely store the event with its deduplication key; only then replace that response with a 2xx. Before fulfilling, also make sure the charge is the one you saved for the order and that its `accepted_at` is None. When it is set, you accepted a short or late payment as paid, perhaps only to refund it, so hold the order for a person to decide. A delivery first made before 25 November 2026 may have no such field, which `accepted_at` reads as None too, so read the charge from the API when `event.created_at` is earlier than that. Use a separate test-order path when testing your integration.

With FastAPI, read the body as bytes before anything parses it:

```python
import os

from fastapi import FastAPI, Request, Response
from velirapay import EventType, InvalidArgumentError, SignatureVerificationError, Webhook

app = FastAPI()


@app.post("/webhooks/velirapay")
async def velirapay_webhook(request: Request) -> Response:
    try:
        event = Webhook.construct_event(
            await request.body(),
            request.headers.get(Webhook.SIGNATURE_HEADER),
            os.environ["VELIRAPAY_WEBHOOK_SECRET"],
        )
    except (SignatureVerificationError, InvalidArgumentError):
        return Response(status_code=400)

    if event.is_verification():
        challenge = event.challenge_response()
        if challenge is None:
            return Response(status_code=400)
        return Response(challenge, media_type="application/json")

    if event.test or not event.is_live_mode():
        return Response(status_code=204)

    if event.is_type(EventType.CHARGE_PAID) and event.charge is not None and event.is_live_mode():
        order_id = event.charge.metadata.get("order_id")  # None for a charge made without one
        if event.charge.accepted_at is not None:
            ...  # You accepted a short or late payment as paid, perhaps only to refund it: hold the order for a person to decide.
        else:
            ...  # Fulfil the order.

    return Response("Add durable event handling before accepting payments.", status_code=503)
```

In Django, the raw body is `request.body` and the header `request.headers.get(Webhook.SIGNATURE_HEADER)`.

Some things to know:

- **Answer the verification challenge.** When an endpoint is added, or its URL changes, VeliraPay sends it a signed `webhook.verification` delivery and sends it nothing else until it answers with HTTP 200 and the challenge, as `event.challenge_response()` gives it. Endpoint URLs must use `https://`.
- **Test mode has its own deliveries.** Each mode has its own endpoints, and `event.mode` says which a delivery belongs to. A handler that serves both, or a URL added in both, should check `event.is_live_mode()` before it ships anything.
- **Read your metadata defensively.** A charge has the metadata it was created with, so one made through a payment link, or without your `order_id`, has none: `event.charge.metadata.get("order_id")` is then `None`.
- **A second signature for a day after a rotation.** For a day after you rotate the signing secret, the `X-VeliraPay-Signature` header carries a `v1` made with the old secret too, so a receiver that still has the old one keeps working. Rotate more than once in a day and each replaced secret keeps signing until its own day is over. `construct_event()` accepts a delivery whichever `v1` matches.
- **Signatures expire.** A signature more than 5 minutes from the current time is rejected, which stops an intercepted delivery from being replayed. Change the limit with the `tolerance` argument, in seconds; `0` turns the age check off.
- **Answer quickly.** A delivery counts as delivered when your endpoint answers with a 2xx status within 15 seconds, so queue slow work. Redirects are not followed, so a 3xx counts as a failure: give the endpoint's final URL.
- **VeliraPay makes up to 14 attempts per delivery.** After the first attempt, retries follow in 1 minute, 5 minutes, 30 minutes, 1 hour, 2 hours, 4 hours and 8 hours, then every 10 hours. A test event gets one attempt, even on a paused endpoint.
- **VeliraPay pauses an endpoint after 15 failed deliveries since its last success.** Test failures, skipped deliveries while paused and failures on VeliraPay's side don't count. Owners and admins get failure alerts at most once a day per endpoint and an extra alert when the endpoint is paused. Once you resume it, use `webhook_endpoints.retry_delivery()` to retry a delivery from the 30-day log. Each manual retry starts a new round of attempts with the same delivery ID.
- **Skip duplicates by event.** A retried delivery keeps its id (`event.id`, also the `X-VeliraPay-Delivery` header), but each endpoint gets its own copy of an event under its own id. `event.event_id` is the same on every copy and is the event's id in the events API, so `event.event_id or event.id` is the key to remember.
- **Fulfil once.** A paid invoice sends both `charge.paid`, for the charge that paid it, and `invoice.paid`. Fulfil on one of them, not both. Before fulfilling on either, check `accepted_at` on the charge that paid, `event.charge` or the paid entry of `event.invoice.charges`. When it is set, you accepted a short or late payment as paid, perhaps only to refund it, so hold the order for a person to decide.
- **Read the coin from each payload.** A charge's `asset` can change once, when it is quoted again in the coin the customer sent ([Short and late payments](#short-and-late-payments)), so take the coin and its amounts from the charge in each delivery rather than the one you created it with.
- **Deliveries can arrive out of order.** When the order matters, fetch the current state with `velirapay.charges.retrieve(event.charge.id)` rather than trusting the payload.
- **Test deliveries.** `webhook_endpoints.test()` and the dashboard's "Send test event" button send a sample `charge.paid` with `event.test` set to `True` and no `event_id`. On a live endpoint, `event.mode` stays `"live"` but `event.is_live_mode()` returns `False` for the sample. Its charge omits fields such as `transactions` and `customer`. The library defaults `processing_fee_paid_by` to `"merchant"`.

`charge.payment_detected` arrives as soon as a transfer to a charge is seen, before it is confirmed: tell the customer, but do not fulfil. It and `charge.late_payment` carry that transfer as `event.transaction` (`txid`, `amount`, `confirmations`, `required_confirmations`, `credited`, `explorer_url`, `seen_at`); for every other event it is `None`.

`payout.sent` arrives when your share of a paid charge has been broadcast, and `payout.confirmed` when the chain has confirmed it. Both carry the charge as `event.charge` and the payout as `event.payout`, the same object `velirapay.payouts.retrieve()` answers with. Book the money on `payout.confirmed`: a broadcast payout can still be dropped and go out again, so `payout.sent` can arrive more than once for a charge, and the `payout_txid` that counts is the one in `payout.confirmed`.

The charge and invoice in a delivery are not quite the ones the API answers with:

- A charge's coin amounts and exchange rate, and those of its `switched_from`, carry all 18 decimal places (`"0.002500000000000000"` rather than `"0.0025"`). Compare amounts as numbers, such as with `Decimal`, not as strings.
- A charge has no `timeline`, `refunds`, `checkout_url`, `receipt_url`, `success_url`, `cancel_url` or `success_message`. Its payment link and invoice carry more than their codes: `charge.payment_link_title` and `charge.invoice_number`, which are `None` on the charges the API answers with.
- An invoice has the fields of the one the API answers with. A delivery queued before the API added them, such as a resend of an older one, has no `expires_at`, `overdue`, `document_url`, `success_url`, `cancel_url` or `success_message`, which then read as `None`.
- `charge.refunded` carries no refund. Read its amount, txid and reason from the event, with `velirapay.events.retrieve(event.event_id).details`.

Fetch the object when you need what a delivery leaves out. The charges that events carry, in the events API, have no `timeline` either.

## Webhook endpoints

List them to see from your code why deliveries are not arriving:

```python
from velirapay import WebhookDeliveryStatus

for endpoint in velirapay.webhook_endpoints.list():
    endpoint.url
    endpoint.events                   # the event types it takes
    endpoint.active
    endpoint.verified                 # it receives nothing until it has answered the challenge
    endpoint.is_receiving()           # both of those
    endpoint.deliveries_count         # of the last 30 days
    endpoint.failed_deliveries_count

for delivery in velirapay.webhook_endpoints.deliveries("12", {"status": WebhookDeliveryStatus.FAILED}):
    delivery.event            # "charge.paid"
    delivery.response_status  # what the endpoint last answered
    delivery.error
```

Retrieve one delivery to see every attempt to send it, the latest first, and the JSON body it carried:

```python
delivery = velirapay.webhook_endpoints.retrieve_delivery("12", "9d2e0b8a-6c1f-4e3a-8b7d-5f3a2c1e0d9b")

for attempt in delivery.attempt_log:
    attempt.request_headers   # the signatures cut out, the timestamp they signed kept
    attempt.response_status   # None when nothing answered
    attempt.response_headers  # a few dozen at most, never cookies
    attempt.response_body     # the first 2,000 characters
    attempt.duration_ms
    attempt.error             # such as a timeout

delivery.payload  # the JSON body, or None for a key without events:read
```

A key with the sensitive `webhook_endpoints:write` permission ticked can also add and change them, up to 10 in each mode and 3 on one host. A new endpoint is sent its verification challenge at once, and the answer that adds it, or rotates its secret, is the only one that carries the signing secret:

```python
from velirapay import EventType

endpoint = velirapay.webhook_endpoints.create(
    {"url": "https://example.com/webhooks/velirapay", "events": [EventType.CHARGE_PAID, EventType.INVOICE_PAID]}
)

endpoint.secret              # "whsec_…", store it now: it is never returned again
endpoint.verification_error  # None once the endpoint answered the challenge

velirapay.webhook_endpoints.update("12", {"active": False})
velirapay.webhook_endpoints.verify("12")  # send the challenge again
velirapay.webhook_endpoints.test("12")    # a sample charge.paid, marked test

rotated = velirapay.webhook_endpoints.rotate_secret("12")
rotated.secret                      # the new one, shown this once
rotated.previous_secret_expires_at  # until when the old one keeps signing too

velirapay.webhook_endpoints.retry_delivery("12", "9d2e0b8a-6c1f-4e3a-8b7d-5f3a2c1e0d9b")
velirapay.webhook_endpoints.delete("12")
```

Adding an endpoint, giving one a new `url`, `verify()`, `test()` and `retry_delivery()` each send the endpoint a request, so they share two limits. Each key gets 10 requests a minute. The account gets 30 a minute across all keys, dashboard users and AI apps in both modes combined. The API returns 429 at either limit. A short wait is [retried](#retries-and-idempotency) for you, and a longer one raises a `RateLimitError` whose `retry_after()` says how many seconds to wait.

If the answer to `create()` or `rotate_secret()` is lost, a retry raises a `ConflictError` rather than giving the secret again: see [Retries and idempotency](#retries-and-idempotency) for what to do.

## Your account

```python
account = velirapay.account.retrieve()

account.display_name
account.support_email
account.support_phone      # "+442071234567", shown to customers next to the support email
account.logo_dark_url      # the logo for a dark background, or None
account.terms_url
account.refund_policy_url
account.accepted_assets    # ["BTC", "ETH", …], the coins it takes right now, in the key's mode
account.mode               # "live" or "test"
account.checkout           # appearance, coin_order, default_coin, success_url, cancel_url, success_message, hide_powered_by, processing_fee_paid_by
account.invoices           # number_prefix, footer, show_business_details
account.checkout_locale    # a CheckoutLocale value, or None
account.invoice_reminders
account.api_payout_address_changes  # whether an owner lets API keys and AI apps change payout addresses

business = account.business    # as entered under Business details in the dashboard's settings
business.type                  # a BusinessType, such as BusinessType.COMPANY
business.legal_name
business.registration_number
business.tax_id
business.address.line1         # also line2, city, postal_code, state and country (ISO 3166 two-letter code)
business.industry              # an Industry, such as Industry.SOFTWARE
business.product_description
business.monthly_volume        # a MonthlyVolume, such as MonthlyVolume.UNDER_50K ("10k_50k")
business.phone                 # in international format
```

Every business field is `None` until it is filled in. `type`, `industry` and `monthly_volume` are also `None` for a value the API adds after this version of the library; `business.get("industry")` still returns it as sent.

The business details are only sent to a key with the sensitive `account:write` permission, which full access does not include. For any other key every business field is `None`, and so is `account.get("business")`, while details that were never filled in come as an object of `None` fields.

The plan is on the account too: `account.plan` (`"free"` or `"pro"`, a `PlanName` value), `account.fee_percent` and `account.pro_ends_at`, with `account.is_pro()`.

A key with the sensitive `account:write` or `payment_settings:write` permission can change the account, in the shape it is read in, with `None` to clear a field:

```python
from velirapay import CheckoutAppearance, CheckoutLocale, Currency

velirapay.account.update({"display_name": "Acme", "checkout": {"appearance": CheckoutAppearance.DARK}})
velirapay.account.update_payment_settings(
    {
        "default_currency": Currency.EUR,
        "underpayment_tolerance": "2",  # in percent: a charge this short still counts as paid
        "checkout_locale": CheckoutLocale.FRENCH,
        "invoice_reminders": True,
    }
)
```

### Overview

```python
overview = velirapay.overview.retrieve()  # the dashboard's last 30 days, in the key's mode; needs overview:read

overview.volume                   # in overview.currency
overview.volume_change_percent    # against the 30 days before; None when nothing was paid then
overview.sent_volume              # what the payouts confirmed in the period came to
overview.paid_charges
overview.conversion_rate_percent  # the share of paid, expired and canceled charges paid; None when none
overview.period.from_             # the first day, a date: the API calls it "from", a Python keyword
overview.funnel.abandoned         # charges that expired or were canceled before any transfer arrived
overview.funnel.assets            # the same per coin
overview.attention.underpaid_charges  # what waits on a person, such as short payments to accept
overview.attention.failing_webhook_endpoints
overview.assets                   # each coin's share of the paid charges
overview.top_payment_links
overview.setup.payout_address     # whether there is one, to tell what is left to set up

for day in overview.daily:
    print(day.date, day.volume, day.paid_charges)
```

Each block is a frozen dataclass, such as `OverviewFunnel` or `OverviewDay`; amounts are strings and days `date` objects.

### Activity log

```python
from datetime import date

from velirapay import ActivityAction

for entry in velirapay.activity.list({"action": "sensitive", "from": date(2026, 11, 1)}):  # needs activity:read
    entry.action      # "api_key.created", an ActivityAction value
    entry.actor       # a member's name, or 'API key "Shop server"'
    entry.ip_address

revoked = velirapay.activity.list({"action": ActivityAction.API_KEY_REVOKED})
```

The log holds what was done in the key's mode and what belongs to no mode, such as sign-ins; pass the key's mode as `network` to leave those out. `from` and `to` take a day, as a `date` or written as YYYY-MM-DD, and any other string raises an `InvalidArgumentError`, since the API would ignore it and list the whole log.

### API keys

```python
from velirapay import ApiKeyPermission

api_key = velirapay.api_keys.create(
    {
        "name": "Shop server",
        "permissions": [ApiKeyPermission.CHARGES_READ, ApiKeyPermission.CHARGES_WRITE],
        "allowed_ips": ["203.0.113.7", "2001:db8::/48"],
    }
)
api_key.key  # "vp_live_…", shown this once

velirapay.api_keys.update(api_key.id, {"allowed_ips": None})  # usable from anywhere again
velirapay.api_keys.revoke(api_key.id)
```

Reading keys needs the sensitive `api_keys:read` permission and changing them `api_keys:write`. Leaving `permissions` out, or `None`, gives full access, which never includes the sensitive permissions: `activity:read`, `account:write`, `payment_settings:write`, `payout_addresses:write`, `webhook_endpoints:write`, `api_keys:read`, `api_keys:write`, `members:read` and `members:write`. `allowed_ips` takes up to 20 IPv4 or IPv6 addresses or ranges. A key can make or change no key with a permission or an address it does not have itself, nor touch a key that reaches further. An account has up to 10 active keys in each mode, and a key is made in the mode of the one that asks. If the answer to `create()` is lost, the new key cannot be shown again, while a `ConflictError` whose `was_replayed()` is true from `update()` means the change was made: see [Retries and idempotency](#retries-and-idempotency).

### Members and invitations

```python
from velirapay import MemberRole

for member in velirapay.members.list():  # needs members:read
    member.name
    member.role  # "owner", "admin", "finance", "support" or "viewer"

velirapay.invitations.create({"email": "grace@example.com", "role": MemberRole.ADMIN})
velirapay.members.update("3", {"role": MemberRole.FINANCE})
velirapay.members.remove("3")  # also revokes the API keys that act for them and switches off their webhook endpoints
```

Changing members and invitations needs the sensitive `members:write` permission, and happens in the name of the member the key acts for, whoever made it or last gave it a sensitive permission it did not have. A removal also switches off the webhook endpoints the member set up and withdraws the invitations they sent, and a member can send 10 invitations an hour. An owner's or admin's key invites people and cancels invitations, and only an owner's key changes a role or removes a member. Owners are never changed or removed this way, and nobody is made one: invitations and role changes take `MemberRole.ADMIN`, `FINANCE`, `SUPPORT` or `VIEWER`. A `ConflictError` whose `was_replayed()` is true from `update()` means the role was changed: see [Retries and idempotency](#retries-and-idempotency).

Taking an admin's role away gives every webhook endpoint of the account, in live and test mode, a new signing secret, and removing an admin does so for every endpoint they did not set up. The old secrets keep signing for a day, and the owners and admins are emailed which endpoints got a new one, which the answer does not say: give each receiver its new secret, from the dashboard, within that day.

### Pro

```python
from velirapay import Asset

payment = velirapay.billing.start_pro_payment({"asset": Asset.BTC})  # with a live key
payment.checkout_url  # where to pay a month of Pro
payment.started       # False when it answers with a payment already waiting: in that coin, or in its own once something was sent to it
```

Paying for Pro needs `billing:write`, which full access includes.

## What the client covers

| Attribute | Methods |
| --- | --- |
| `charges` | `create`, `retrieve`, `list`, `iterator`, `send`, `cancel`, `accept`, `record_refund`, `simulate`, `refund_requests`, `retrieve_refund_request`, `start_refund`, `set_refund_address`, `mark_refund_sent`, `complete_refund`, `resend_refund_link`, `cancel_refund` |
| `invoices` | `create`, `retrieve`, `list`, `iterator`, `send`, `void` |
| `payment_links` | `create`, `retrieve`, `update`, `list`, `iterator`, `archive`, `restore` |
| `coupons` | `create`, `retrieve`, `update`, `list`, `iterator`, `delete` |
| `assets` | `list` |
| `payouts` | `retrieve` (by the charge's id), `list`, `iterator`, `summary` |
| `payout_addresses` | `list`, `update`, `delete` |
| `events` | `retrieve`, `list`, `iterator` |
| `webhook_endpoints` | `create`, `retrieve`, `update`, `delete`, `list`, `iterator`, `verify`, `test`, `rotate_secret`, `deliveries`, `retrieve_delivery`, `retry_delivery` |
| `account` | `retrieve`, `update`, `update_payment_settings` |
| `overview` | `retrieve` |
| `activity` | `list`, `iterator` |
| `api_keys` | `create`, `update`, `revoke`, `list`, `iterator` |
| `members` | `update`, `remove`, `list`, `iterator` |
| `invitations` | `create`, `cancel`, `list`, `iterator` |
| `billing` | `start_pro_payment` |

Most endpoints need a permission, which a key with full access has, except the sensitive ones, such as `webhook_endpoints:write` and `api_keys:write`: only a key with them ticked has those. A key without the permission an endpoint needs gets a `PermissionDeniedError` naming it.

For an endpoint the library has no method for yet, send the request yourself: `velirapay.request("GET", "/v1/charges", {"per_page": 5})` answers with the response, whose `json()` decodes it.

## Lists and pagination

`list()` methods answer with one page, newest first (members oldest first). Pass `page` and `per_page` (up to 100, 25 by default):

```python
page = velirapay.charges.list({"status": "paid", "per_page": 100})

for charge in page:
    ...

page.total
page.has_more()
following = page.next_page()  # None on the last page
page.meta                     # everything the API sent with the list, its position included
```

`iterator()` walks every page, fetching each one as it is reached. When objects leave the list meanwhile, as when you archive the active payment links it gives you, those after them move onto a page already read and are passed over, so collect the list before changing what it filters by:

```python
for charge in velirapay.charges.iterator({"status": "paid"}):
    ...
```

`assets.list()` answers with a single page holding every coin, whose `currencies` lists the currencies prices can be asked in. It and the activity log's pages have `mode`, the mode of the key that asked. `payouts.summary()` answers with a `PayoutSummaryList` and `payout_addresses.list()` with a `PayoutAddressList`: lists like any other, which also have the answer's `meta` and `mode`, and on the payout addresses `api_payout_address_changes`. `overview.retrieve()` has `mode` too, and anything else an answer carries is in `velirapay.last_response().json()`.

## Constants

Every set of values the API uses is an enum, and each member is also a `str`, so a member and its value can be used interchangeably:

| Enum | Values |
| --- | --- |
| `Asset` | The coins, each on one network, such as `BTC`, `USDT` (on Ethereum) and `USDT_TRON` |
| `ChargeStatus` | `pending`, `underpaid`, `paid`, `expired`, `canceled` |
| `InvoiceStatus` | `open`, `paid`, `void` |
| `RefundRequestStatus` | `awaiting_address`, `awaiting_transfer`, `confirming`, `refunded`, `canceled`, `expired` |
| `PaymentLinkStatus` | `active`, `archived` |
| `PricingType` | `fixed`, `open` |
| `PayoutStatus` | `pending`, `sending`, `sent`, `failed`, `manual` |
| `EventType` | The events webhooks and the events API report, such as `charge.paid` |
| `WebhookDeliveryStatus` | `pending`, `succeeded`, `failed` |
| `Currency` | `USD`, `EUR`, `GBP`, `CAD`, `AUD`, `CHF`, `TRY` |
| `AddressNetwork` | The network families of payout addresses: `bitcoin`, `litecoin`, `dogecoin`, `bitcoincash`, `zcash`, `evm`, `bsc`, `base`, `arbitrum`, `polygon`, `tron`, `monero`, `solana` |
| `MemberRole` | `owner`, `admin`, `finance`, `support`, `viewer` |
| `ApiKeyPermission` | What a restricted API key may do, such as `charges:read` |
| `ActivityAction` | What the activity log records, such as `api_key.created` |
| `Mode` | `live`, `test` |
| `PlanName` | `free`, `pro` |
| `AccountType` | `personal`, `organization` |
| `CheckoutAppearance` | `auto`, `light`, `dark` |
| `FeePayer` | Who pays the processing fee: `merchant`, `customer` |
| `CheckoutLocale` | `en`, `fr`, `de`, `es`, `tr`, `pt`, `ru`, `ar` |
| `BusinessType`, `Industry`, `MonthlyVolume` | An account's business details |

Parameters take a member or a plain string. The attributes of answers stay strings, such as `charge.status`, because the API adds values over time: compare them with a member, as in `charge.status == ChargeStatus.PAID`, or use a helper such as `charge.is_paid()`. A few attributes are the enum itself, and `None` for a value this version of the library does not know: `business.type`, `business.industry`, `business.monthly_volume` and `coin.asset()`.

## Errors

A failed request raises an error carrying the API's message. They are all importable from `velirapay` and are all a `VeliraPayError`:

| Error | When |
| --- | --- |
| `AuthenticationError` | The API key is missing, wrong or revoked (401). |
| `PermissionDeniedError` | The API key may not do this (403): a restricted key without the permission the endpoint needs, such as `charges:write`, or a key used from an IP address it does not allow. The message names which. An owner or admin can change the key's permissions and addresses in the dashboard; the key itself stays the same. |
| `NotFoundError` | The object does not exist, or belongs to the other mode (404). |
| `ConflictError` | The object cannot make that change (409), such as canceling a charge once a transfer to it has been seen, accepting one that is neither underpaid nor late, paying a live charge by simulation, sending or voiding an invoice that is no longer open, or sending one that has expired. Also an idempotency key used for a different request, or held by a request still being processed, which is [retried](#retries-and-idempotency) for you, and a repeated write whose answer is never kept, because it carried a secret or changed an API key or a member, for which `was_replayed()` is true. |
| `ValidationError` | The request has invalid fields (422). `errors()` lists them by field, and `first_error("amount")` gives the first message for one. |
| `RateLimitError` | Too many requests (429), including an invoice or a charge emailed again within 10 minutes, the hourly limit on emails to customers and the limit on new charges. `retry_after()` says how many seconds to wait. |
| `ServerError` | VeliraPay had a problem (5xx), such as no exchange rate being available to create a charge with (503). |
| `InvalidRequestError` | Any other 4xx, such as an ASCII `Idempotency-Key` longer than 255 bytes (400), or a redirect, which is not followed. |
| `UnexpectedResponseError` | A 2xx response the library cannot read. The write may have succeeded. If you retry it, reuse the error’s `idempotency_key` when present. |
| `ApiConnectionError` | The API could not be reached, or its answer not read, after any retries. |
| `SignatureVerificationError` | A webhook's signature is missing, does not match, or is too old. |
| `InvalidArgumentError` | The library was given something it cannot use, such as an API key that does not start with `vp_live_` or `vp_test_`, or an amount that is not a number. It is a `ValueError` too. |

Every error from an API answer is an `ApiError`, with `status`, `body` (the decoded response), `response`, `header(name)` and `retry_after()`.

`ConflictError`, `RateLimitError`, `ServerError`, `UnexpectedResponseError` and `ApiConnectionError` also have `idempotency_key`, including keys generated by the library. It is `None` when the request carried no key, such as a read.

If a write times out and its retry hits a rate limit, the original write may have succeeded. Wait for `retry_after()` seconds when given, then retry the same request with that key.

```python
from velirapay import ApiError, ValidationError

try:
    velirapay.charges.create({"amount": "0", "currency": "EUR", "asset": "BTC"})
except ValidationError as error:
    error.errors()  # {"amount": ["…"]}
except ApiError as error:
    error.status
```

## Retries and idempotency

Each key can make 120 requests a minute. The limit across keys on the same IPv4 address or IPv6 /64 is 600 requests a minute.

Requests that fail with a network error, a rate limit (429) or an outage (502, 503, 504, and Cloudflare's 520 to 524) are tried again up to twice, waiting a little longer each time, or as long as the API's `Retry-After` header asks. A 500 is retried for reads only, since a write may have been carried out. A 409 is retried only when it carries a `Retry-After`: that is the API still working on an earlier request with the same idempotency key, and the retry gets that request's response once it is done. A `Retry-After` longer than `max_retry_after` (10 seconds unless [configured](#configuration) otherwise) is not waited out: the error is raised straight away, and its `retry_after()` says how long to wait.

While retries are on, each write carries an `Idempotency-Key` header, so the API carries out a retried request once. The library makes up a key per call; pass your own to make a call safe to repeat across processes, such as after a crash:

```python
charge = velirapay.charges.create(
    {"amount": "49.90", "currency": "EUR", "asset": "BTC"},
    idempotency_key="order-1042-attempt-1",
)

response = velirapay.last_response()
response is not None and response.was_replayed()  # True when the API answered from an earlier request
```

For 24 hours, a request repeating a key gets the first successful response, and `velirapay.last_response().was_replayed()` is then true. A request the API refused (4xx), or that failed before anything was saved, stores nothing, so repeating it runs it again. One that failed on the API's side after something was saved, or whose answer never came back, keeps its key: a repeat is answered with a conflict (409) that is not a replay, so read the object and send the request under a new key. Reuse a key only to retry the same request, and give a new attempt a new key: a charge replacing one that expired, created under the first one's key, would get the expired charge back for a day, hence keys such as `order-1042-attempt-1` rather than the bare order number. Reusing a key with different serialized JSON body bytes raises a `ConflictError`, even if only property order or whitespace changed. Keep the serialized body unchanged on a retry. A key covers one account, one mode, one method and one path, and is at most 255 bytes; every API key of that account and mode shares it, so two servers using different API keys still create one charge for one idempotency key.

The library requires a nonblank, printable ASCII key, where each character is one byte. A blank or non-ASCII value raises `InvalidArgumentError` before a request is sent.

Three answers carry a secret that is shown once and never kept, so they cannot be replayed: the key that `api_keys.create()` makes, and the signing secret of `webhook_endpoints.create()` and `rotate_secret()`. Repeating one of these, which a retry after a lost answer does, raises a `ConflictError` whose `was_replayed()` is true. The write was carried out, but its secret is gone:

- **`api_keys.create()`**: the key exists. Find it with `api_keys.list()`, revoke it, and create another.
- **`webhook_endpoints.create()`**: the endpoint exists with a secret nobody holds. Rotate its secret, since nothing depends on it yet, or delete the endpoint and add it again.
- **`webhook_endpoints.rotate_secret()`**: the secret was rotated. Rotate again to get one you can read. The one your receiver has keeps signing until its own day is over, counted from the lost rotation, so put the new one into the receiver within that time. `previous_secret_expires_at` then says when the lost one stops.

```python
from velirapay import ConflictError

try:
    endpoint = velirapay.webhook_endpoints.create(
        {"url": "https://example.com/webhooks/velirapay", "events": ["charge.paid"]},
        idempotency_key="endpoint-1",
    )
except ConflictError as error:
    if not error.was_replayed():
        raise

    ...  # The endpoint was added, but its secret is lost: rotate it.
```

Revoking an API key and removing a member are never replayed either, since who may do so is decided on every request: when a retry of `api_keys.revoke()` or `members.remove()` is answered with a `ConflictError` whose `was_replayed()` is true, the earlier attempt went through, so the call returns as usual. Changing a key or a member's role is not replayed for the same reason, and `api_keys.update()` and `members.update()` still raise that `ConflictError`: the change was made, so read the key or the member again with `list()` rather than revoking the key or repeating the change.

## Test mode

Keys starting with `vp_test_` work in test mode: charges are paid with test coins on each chain's test network, and nothing touches real funds. Test and live objects are fully separate: a live key cannot see test charges, and each mode has its own webhooks. Invoices and charge emails only go to members of your account.

```python
velirapay.is_test_mode()  # read from the key's prefix

# Pay a test charge without any coins: it becomes paid, and the webhooks go out as for a real payment.
# On a test charge that expired or was canceled, the payment arrives late and waits for charges.accept(). An amount with more decimal places than the coin has is refused.
velirapay.charges.simulate("k3v9x2m7q8wz")
velirapay.charges.simulate("k3v9x2m7q8wz", {"amount": "0.001"})  # less than is due, to try an underpayment
```

BNB Chain, Base, Arbitrum One, Polygon and Zcash have no test mode, so their coins can only be used with a live key.

Every key starts with `vp_live_` or `vp_test_`, and the client raises an `InvalidArgumentError` for any other, which the API would refuse.

## Configuration

```python
import os

from velirapay import VeliraPayClient

velirapay = VeliraPayClient(
    os.environ["VELIRAPAY_API_KEY"],
    base_url="https://api.velirapay.com",  # the default
    max_retries=2,          # 0 turns retries off
    max_retry_after=10,     # the longest Retry-After, in seconds, waited out before trying again
    timeout=30,             # seconds an attempt may wait to connect, and each time it waits for more of the answer
    app_info="MyShop/2.1",  # added to the User-Agent
)
```

Requests go through `urllib` from the standard library, which follows the `HTTPS_PROXY` and `NO_PROXY` environment variables. To trust other certificates, pass `transport=UrllibTransport(ssl_context=...)`. Any callable that takes an `HttpRequest` and answers with an `ApiResponse` can be the `transport`, such as one that sends requests through your own HTTP client or one that answers your tests; it raises an `OSError` when the API cannot be reached, which is retried like any network error.

A client can be shared between threads, and `last_response()` gives the response to the most recent request of the thread that asks. The client is synchronous; from async code, run its calls in a thread, such as with `await asyncio.to_thread(velirapay.charges.create, params)`.

## Testing your integration

To test your webhook handler, sign a payload yourself: `Webhook.signature_header()` gives the header VeliraPay would send with it.

```python
import json

from velirapay import Webhook

payload = json.dumps(
    {
        "id": "a5f4b1c2-6d7e-4f80-9a1b-2c3d4e5f6a7b",
        "event_id": None,
        "event": "charge.paid",
        "mode": "test",
        "created_at": "2026-11-12T10:00:00.000000Z",
        "data": {"charge": {"code": "k3v9x2m7q8wz", "status": "paid", "metadata": {"order_id": "1042"}}},
    }
)
headers = {Webhook.SIGNATURE_HEADER: Webhook.signature_header(payload, "whsec_test")}

# Post the payload with these headers to your endpoint, such as with your framework's test client.
```

To test code that calls the API, give the client a transport that answers for it:

```python
from velirapay import ApiResponse, HttpRequest, VeliraPayClient


def transport(request: HttpRequest) -> ApiResponse:
    return ApiResponse(200, {"Content-Type": "application/json"}, '{"data": {"id": "k3v9x2m7q8wz", "status": "paid"}}')


velirapay = VeliraPayClient("vp_test_example", transport=transport)

assert velirapay.charges.retrieve("k3v9x2m7q8wz").is_paid()
```

## Development

```bash
python -m pip install -e . --group dev
python -m unittest   # the tests
mypy                 # the types, in strict mode
ruff format --check && ruff check
```

## License

MIT. See [LICENSE](https://github.com/VeliraPay/velirapay-python/blob/main/LICENSE).

"""The parameters each endpoint takes, under the names the API gives them.

They are plain dicts: a key left out is not sent, and a key set to None is sent as null, which clears a field.
Enum members, such as Asset.BTC or Currency.EUR, can be passed wherever their values can, and so can plain strings.
What the library read, such as a link's custom_fields or a charge's customer.address, can be passed back as it is.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import NotRequired, Required, TypeAlias, TypedDict

from ._enums import (
    ActivityAction,
    ApiKeyPermission,
    Asset,
    BusinessType,
    ChargeStatus,
    CheckoutAppearance,
    CheckoutLocale,
    Currency,
    EventType,
    FeePayer,
    Industry,
    InvoiceStatus,
    MemberRole,
    Mode,
    MonthlyVolume,
    PaymentLinkStatus,
    PayoutStatus,
    PricingType,
    QuestionType,
    WebhookDeliveryStatus,
)
from ._resources.account import AccountBusiness, AccountCheckout, AccountInvoices, Address
from ._resources.charge import CustomFieldAnswer
from ._resources.payment_link import CheckoutQuestion

Amount: TypeAlias = str | int | float | Decimal
"""An amount of money or of a coin, sent as a decimal string. A str is sent unchanged.

A Decimal keeps its exact value. Only trailing zeros beyond the field's limit are dropped.

Floats below 1e12 are rounded to 14 significant digits and written without an exponent.
For larger amounts the client keeps enough digits to read back the same float.
"""

Metadata: TypeAlias = Mapping[str, str | int | float | bool | None]
"""Your own key-value data: up to 20 keys of at most 40 characters, each a string of at most 500 characters, a number, a boolean or None."""

Moment: TypeAlias = str | datetime | date
"""A moment, as ISO 8601 or a datetime, sent in UTC, a datetime without a time zone being taken as UTC; a date is sent as YYYY-MM-DD."""


class PageParams(TypedDict, total=False):
    """Which page of a list to fetch."""

    page: int
    per_page: int


class CustomerParams(TypedDict, total=False):
    """What you know about the customer paying a charge. ip_address and user_agent are the customer's, not your server's."""

    email: str | None
    name: str | None
    business_name: str | None
    tax_id: str | None
    """A tax or VAT number; a European VAT number is kept in capitals with no separators, such as "DE123456789"."""
    address: AddressParams | Address | None
    """The customer's billing address; country is required whenever another key is given."""
    ip_address: str | None
    user_agent: str | None
    reference: str | None
    phone: str | None
    country: str | None
    metadata: Metadata | None


class CustomFieldParams(TypedDict):
    """A labelled detail to keep with a charge, which takes up to ten, each value up to 2,000 characters."""

    label: str
    value: str


class ChargeCreateParams(TypedDict, total=False):
    """A new charge. amount and currency are required unless a payment_link is given, which gives the currency, and the price when it is fixed."""

    asset: Required[Asset | str]
    amount: Amount
    currency: Currency | str
    payment_link: str | None
    customer: CustomerParams | None
    customer_email: str | None
    coupon: str | None
    description: str | None
    metadata: Metadata | None
    custom_fields: Sequence[CustomFieldParams | CustomFieldAnswer] | None
    success_url: str | None
    cancel_url: str | None
    success_message: str | None
    send_email: bool
    processing_fee_paid_by: FeePayer | str | None
    """Who pays the processing fee: "customer" has it added on top of the price, given back as processing_surcharge; left out or None, the payment link's choice or else the account's default applies."""


class ChargeListParams(PageParams, total=False):
    """Which charges to list. search takes part of a charge's code, customer email, customer name or description, or exactly its deposit address, a transaction hash, its payout hash or the customer's IP address."""

    status: ChargeStatus | str
    asset: Asset | str
    payment_link: str
    search: str
    created_from: Moment
    created_to: Moment


class RefundParams(TypedDict, total=False):
    """A refund you sent the customer from your own wallet, in the charge's coin."""

    amount: Required[Amount]
    txid: str | None
    reason: str | None


class SimulateParams(TypedDict, total=False):
    """How much of the charge's coin a simulated payment sends; the whole amount due when left out."""

    amount: Amount | None


class RefundRequestCreateParams(TypedDict, total=False):
    """A refund to start, in the charge's coin. address is where the customer already told you to send it; left out, they are asked for one."""

    amount: Required[Amount]
    reason: str | None
    address: str | None


class RefundAddressParams(TypedDict):
    """The address the customer gave you for a refund, on the charge's network and mode."""

    address: str


class RefundSentParams(TypedDict):
    """The hash of the transaction you sent a refund in."""

    txid: str


class RefundCompleteParams(TypedDict, total=False):
    """The hash of the transaction that carried a refund recorded on your word, when there is one."""

    txid: str | None


class InvoiceItemParams(TypedDict):
    """A line of an itemised invoice. tax_rate is in percent, from 0 to 100, added on top of the line after any discount."""

    description: str
    quantity: Amount
    unit_amount: Amount
    tax_rate: NotRequired[Amount | None]


class InvoiceCreateParams(TypedDict, total=False):
    """A new invoice, for a single amount or a list of items. It names its customer by customer_name, customer_email or both, a name such as a username being enough, and send_email needs customer_email; due_at is a day, as YYYY-MM-DD or a date; expires_at is when it stops taking new payments, a day meaning 23:59:59 UTC that day.

    discount_percent or discount_amount, never both and only with items, is taken off the items before tax: a percentage
    above 0 and below 100, or an amount in the invoice's currency less than the items come to.
    """

    customer_name: str | None
    customer_email: str | None
    customer_business_name: str | None
    customer_tax_id: str | None
    customer_address: AddressParams | Address | None
    collect_billing_details: bool
    currency: Required[Currency | str]
    amount: Amount
    items: Sequence[InvoiceItemParams]
    discount_percent: Amount | None
    discount_amount: Amount | None
    memo: str | None
    due_at: str | date | None
    expires_at: Moment | None
    success_url: str | None
    cancel_url: str | None
    success_message: str | None
    send_email: bool
    processing_fee_paid_by: FeePayer | str | None
    """Who pays the processing fee once the customer picks a coin: "customer" has it added on top of the total; None follows the account's default as it is when the customer pays."""


class InvoiceListParams(PageParams, total=False):
    """Which invoices to list."""

    status: InvoiceStatus | str
    search: str
    overdue: bool


class CheckoutQuestionParams(TypedDict, total=False):
    """A question a payment link's checkout asks. Only label is needed: a question without a type is short text.

    min and max are strings: for text and textarea the fewest and most characters, for number the lowest and highest
    value, and for date the earliest and latest as YYYY-MM-DD. pattern is a regular expression the whole answer to a
    text question has to match, and pattern_hint the message shown when it does not.
    """

    label: Required[str]
    type: QuestionType | str
    required: bool
    placeholder: str | None
    help: str | None
    options: Sequence[str] | None
    min: str | None
    max: str | None
    pattern: str | None
    pattern_hint: str | None


class _PaymentLinkOptions(TypedDict, total=False):
    amount: Amount | None
    description: str | None
    suggested_amounts: Sequence[Amount] | None
    min_amount: Amount | None
    max_amount: Amount | None
    accepted_assets: Sequence[Asset | str] | None
    success_url: str | None
    cancel_url: str | None
    collect_name: bool
    require_email: bool
    collect_billing_details: bool
    success_message: str | None
    custom_fields: Sequence[CheckoutQuestionParams | CheckoutQuestion]
    expires_at: Moment | None
    max_payments: int | None
    processing_fee_paid_by: FeePayer | str | None
    """Who pays the processing fee on the link's payments: "customer" has it added on top of the price; None follows the account's default as it is when each customer pays, and on update puts the link back on it."""


class PaymentLinkCreateParams(_PaymentLinkOptions):
    """A new payment link. amount is the price of a fixed one, and None for accepted_assets takes every coin the account takes."""

    title: str
    pricing_type: PricingType | str
    currency: Currency | str


class PaymentLinkUpdateParams(_PaymentLinkOptions, total=False):
    """What to change about a payment link."""

    title: str
    pricing_type: PricingType | str
    currency: Currency | str


class PaymentLinkListParams(PageParams, total=False):
    """Which payment links to list. accepting_payments is True for only the links taking payments (active, not past expires_at and short of max_payments in paid charges), False for only those that cannot: archived, past expires_at or at max_payments."""

    status: PaymentLinkStatus | str
    accepting_payments: bool
    search: str


class CouponCreateParams(TypedDict, total=False):
    """A new coupon taking either percent_off or amount_off. code is 3 to 32 letters, digits, dashes or underscores, stored in capitals; currency is required with amount_off or min_amount; empty payment_links takes every link, and charges made without one."""

    code: Required[str]
    percent_off: Amount | None
    amount_off: Amount | None
    currency: Currency | str | None
    min_amount: Amount | None
    max_redemptions: int | None
    once_per_customer: bool
    payment_links: Sequence[str] | None
    active: bool
    expires_at: Moment | None


class CouponUpdateParams(TypedDict, total=False):
    """What to change about a coupon's limits; payment_links replaces the whole list."""

    max_redemptions: int | None
    once_per_customer: bool
    payment_links: Sequence[str] | None
    active: bool
    expires_at: Moment | None


class CouponListParams(PageParams, total=False):
    """Which coupons to list."""

    search: str


class PayoutListParams(PageParams, total=False):
    """Which payouts to list. search takes a charge id or a transaction hash."""

    status: PayoutStatus | str
    asset: Asset | str
    search: str


class EventListParams(PageParams, total=False):
    """Which events to list. charge and invoice take an id."""

    type: EventType | str
    charge: str
    invoice: str


class _WebhookEndpointOptions(TypedDict, total=False):
    description: str | None
    active: bool


class WebhookEndpointCreateParams(_WebhookEndpointOptions):
    """A new webhook endpoint, at a public https:// URL."""

    url: str
    events: Sequence[EventType | str]


class WebhookEndpointUpdateParams(_WebhookEndpointOptions, total=False):
    """What to change about a webhook endpoint. A new url is verified again."""

    url: str
    events: Sequence[EventType | str]


class WebhookDeliveryListParams(PageParams, total=False):
    """Which deliveries to list: status is a WebhookDeliveryStatus, such as "failed", and event an EventType."""

    status: WebhookDeliveryStatus | str
    event: EventType | str


class _ApiKeyOptions(TypedDict, total=False):
    permissions: Sequence[ApiKeyPermission | str] | None
    allowed_ips: Sequence[str] | None


class ApiKeyCreateParams(_ApiKeyOptions):
    """A new API key. Leaving permissions out, or None, gives full access, and allowed_ips (IPv4 or IPv6 addresses or ranges) anywhere."""

    name: str


class ApiKeyUpdateParams(_ApiKeyOptions, total=False):
    """What to change about an API key: None permissions gives full access, and None allowed_ips anywhere."""

    name: str


class MemberUpdateParams(TypedDict):
    """A member's new role: a MemberRole other than OWNER, such as "finance"."""

    role: MemberRole | str


class InvitationCreateParams(TypedDict):
    """Who to invite, and in which role: a MemberRole other than OWNER, such as "admin"."""

    email: str
    role: MemberRole | str


ActivityListParams = TypedDict(
    "ActivityListParams",
    {
        "page": int,
        "per_page": int,
        "action": ActivityAction | str,
        "person": str,
        "q": str,
        "from": str | date,
        "to": str | date,
        "network": Mode | str,
    },
    total=False,
)
"""Which entries of the activity log to list. action takes an action or "sensitive", q a subject or the start of an IP address, from and to a day, as a date or written as YYYY-MM-DD, and network the key's own mode, to leave out what belongs to none."""


class AssetListParams(TypedDict, total=False):
    """The currency of the prices; the account's default when left out."""

    currency: Currency | str


class PayoutAddressUpdateParams(TypedDict):
    """Where a network's payouts go."""

    address: str


class ProPaymentParams(TypedDict):
    """The coin to pay for Pro in."""

    asset: Asset | str


class AccountCheckoutParams(TypedDict, total=False):
    """How the checkout looks and what it falls back on."""

    appearance: CheckoutAppearance | str
    coin_order: Sequence[Asset | str]
    default_coin: Asset | str | None
    success_url: str | None
    cancel_url: str | None
    success_message: str | None
    hide_powered_by: bool
    processing_fee_paid_by: FeePayer | str
    """Who pays the processing fee when a charge, payment link or invoice does not say: "merchant" or "customer"."""


class AccountInvoicesParams(TypedDict, total=False):
    """How invoices are numbered and printed."""

    number_prefix: str | None
    footer: str | None
    show_business_details: bool


class AddressParams(TypedDict, total=False):
    """A postal address."""

    line1: str | None
    line2: str | None
    city: str | None
    postal_code: str | None
    state: str | None
    country: str | None


class AccountBusinessParams(TypedDict, total=False):
    """Who runs the account and what it sells."""

    type: BusinessType | str | None
    legal_name: str | None
    registration_number: str | None
    tax_id: str | None
    address: AddressParams | Address
    industry: Industry | str | None
    product_description: str | None
    monthly_volume: MonthlyVolume | str | None
    phone: str | None


class AccountUpdateParams(TypedDict, total=False):
    """What to change about the account, in the shape it is read in; None clears a field."""

    name: str
    display_name: str | None
    website_url: str | None
    support_email: str | None
    support_phone: str | None
    terms_url: str | None
    refund_policy_url: str | None
    brand_color: str | None
    checkout: AccountCheckoutParams | AccountCheckout
    invoices: AccountInvoicesParams | AccountInvoices
    business: AccountBusinessParams | AccountBusiness


class PaymentSettingsUpdateParams(TypedDict, total=False):
    """What to change about how payments are taken. checkout_locale is a CheckoutLocale, such as "fr", or None."""

    default_currency: Currency | str
    underpayment_tolerance: Amount
    overpayment_threshold: Amount
    checkout_locale: CheckoutLocale | str | None
    invoice_reminders: bool

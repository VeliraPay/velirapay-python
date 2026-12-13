"""Invoices and their lines."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from .._enums import InvoiceStatus
from ._base import (
    ApiResource,
    boolean,
    calendar_day,
    nullable_bool,
    nullable_string,
    record,
    records,
    string,
    timestamp,
)
from .account import Address


@dataclass(frozen=True, slots=True)
class InvoiceCharge:
    """A charge made to pay an invoice, one per coin the customer tried."""

    id: str
    """The charge's id."""

    status: str
    """One of the ChargeStatus values."""

    asset: str
    """The coin the customer tried to pay in."""

    paid_at: datetime | None = None
    """When the charge was paid."""

    accepted_at: datetime | None = None
    """When you accepted a short or late payment as paid, which is how the charge became paid; None for a charge the payment itself covered."""


class Invoice(ApiResource):
    """A bill addressed to one customer, by name, email or both, paid through a hosted page in the coin they choose."""

    __slots__ = ()

    @property
    def id(self) -> str:
        """The invoice's public code, also the last segment of its hosted URL."""
        return string(self._attributes, "id", string(self._attributes, "code"))

    @property
    def number(self) -> str:
        """The invoice number shown to the customer."""
        return string(self._attributes, "number")

    @property
    def status(self) -> str:
        """One of the InvoiceStatus values: open, paid or void."""
        return string(self._attributes, "status")

    @property
    def overdue(self) -> bool | None:
        """Whether the invoice is open past its due date; None in a delivery sent before webhooks carried it."""
        return nullable_bool(self._attributes, "overdue")

    @property
    def customer_name(self) -> str | None:
        """Who the invoice is addressed to, such as a name or a username, or None when it gives only an email address."""
        return nullable_string(self._attributes, "customer_name")

    @property
    def customer_email(self) -> str | None:
        """Where the invoice and the receipt are emailed, or None when it gives only a name, and then cannot be sent."""
        return nullable_string(self._attributes, "customer_email")

    @property
    def customer_business_name(self) -> str | None:
        """The customer's business name, or None when none was given."""
        return nullable_string(self._attributes, "customer_business_name")

    @property
    def customer_tax_id(self) -> str | None:
        """The customer's tax or VAT number, or None when none was given; a European VAT number is in capitals with no separators and its country prefix, such as "DE123456789"."""
        return nullable_string(self._attributes, "customer_tax_id")

    @property
    def customer_address(self) -> Address | None:
        """The customer's billing address, or None when none was given."""
        address = record(self._attributes, "customer_address")

        return Address(address) if address is not None else None

    @property
    def collect_billing_details(self) -> bool:
        """Whether the invoice's page asks the customer for their billing details."""
        return boolean(self._attributes, "collect_billing_details")

    @property
    def processing_fee_paid_by(self) -> str | None:
        """Who pays the processing fee once the customer picks a coin, one of the FeePayer values: "merchant" or "customer", who has it added on top of the total; None follows the account's default (account.checkout.processing_fee_paid_by) as it is when the customer pays."""
        return nullable_string(self._attributes, "processing_fee_paid_by")

    @property
    def memo(self) -> str | None:
        """A note shown on the invoice."""
        return nullable_string(self._attributes, "memo")

    @property
    def amount(self) -> str:
        """The total due."""
        return string(self._attributes, "amount", "0")

    @property
    def currency(self) -> str:
        """The fiat currency, one of the Currency values such as "USD"."""
        return string(self._attributes, "currency")

    @property
    def items(self) -> list[InvoiceItem]:
        """The lines of an itemised invoice."""
        return [InvoiceItem(item) for item in records(self._attributes, "items")]

    @property
    def due_at(self) -> date | None:
        """The day the invoice is due."""
        return calendar_day(self._attributes, "due_at")

    @property
    def expires_at(self) -> datetime | None:
        """When the invoice stops taking new payments, or None when it stays open until paid or voided."""
        return timestamp(self._attributes, "expires_at")

    @property
    def hosted_url(self) -> str:
        """The page where the customer pays."""
        return string(self._attributes, "hosted_url")

    @property
    def document_url(self) -> str | None:
        """The printable invoice; None in a delivery sent before webhooks carried it."""
        return nullable_string(self._attributes, "document_url")

    @property
    def charges(self) -> list[InvoiceCharge]:
        """The charges made to pay the invoice, one per coin the customer tried."""
        return [
            InvoiceCharge(
                id=string(charge, "id", string(charge, "code")),
                status=string(charge, "status"),
                asset=string(charge, "asset"),
                paid_at=timestamp(charge, "paid_at"),
                accepted_at=timestamp(charge, "accepted_at"),
            )
            for charge in records(self._attributes, "charges")
        ]

    @property
    def sent_at(self) -> datetime | None:
        """When the first invoice email entered the queue. Reminders leave this unchanged."""
        return timestamp(self._attributes, "sent_at")

    @property
    def viewed_at(self) -> datetime | None:
        """When the customer first opened it."""
        return timestamp(self._attributes, "viewed_at")

    @property
    def paid_at(self) -> datetime | None:
        """When it was paid."""
        return timestamp(self._attributes, "paid_at")

    @property
    def voided_at(self) -> datetime | None:
        """When it was voided."""
        return timestamp(self._attributes, "voided_at")

    @property
    def created_at(self) -> datetime | None:
        """When it was created."""
        return timestamp(self._attributes, "created_at")

    @property
    def success_url(self) -> str | None:
        """The page the customer is offered a button back to once they have paid."""
        return nullable_string(self._attributes, "success_url")

    @property
    def cancel_url(self) -> str | None:
        """The page the customer can go back to from the invoice without paying."""
        return nullable_string(self._attributes, "cancel_url")

    @property
    def success_message(self) -> str | None:
        """What the customer is told once they have paid, or None when the account's own message applies."""
        return nullable_string(self._attributes, "success_message")

    @property
    def subtotal(self) -> str | None:
        """What the items came to before the discount and tax, or None for an invoice whose items carry neither, whose amount is then their sum."""
        return nullable_string(self._attributes, "subtotal")

    @property
    def discount(self) -> str | None:
        """What the discount took off the items before tax, in the invoice's currency, or None when there is none."""
        return nullable_string(self._attributes, "discount")

    @property
    def discount_percent(self) -> str | None:
        """The percentage the discount took off, or None for a fixed discount or none."""
        return nullable_string(self._attributes, "discount_percent")

    @property
    def tax(self) -> str | None:
        """The tax added on top of the items at their tax rates, after the discount, or None for an invoice without a breakdown."""
        return nullable_string(self._attributes, "tax")

    def is_open(self) -> bool:
        """Whether the invoice can still be paid; past its expires_at, only a payment already started can be finished."""
        return self.status == InvoiceStatus.OPEN

    def is_paid(self) -> bool:
        """Whether the invoice was paid."""
        return self.status == InvoiceStatus.PAID

    def is_void(self) -> bool:
        """Whether the invoice was voided."""
        return self.status == InvoiceStatus.VOID


class InvoiceItem(ApiResource):
    """A line on an itemised invoice."""

    __slots__ = ()

    @property
    def description(self) -> str:
        """What the line is for."""
        return string(self._attributes, "description")

    @property
    def quantity(self) -> str:
        """How many units the line bills."""
        return string(self._attributes, "quantity", "1")

    @property
    def unit_amount(self) -> str:
        """The price of one unit, in the invoice's currency."""
        return string(self._attributes, "unit_amount", "0")

    @property
    def total(self) -> str:
        """The quantity times the unit amount, before tax."""
        return string(self._attributes, "total", "0")

    @property
    def tax_rate(self) -> str | None:
        """The tax rate on the line, in percent, or None when it carries none."""
        return nullable_string(self._attributes, "tax_rate")

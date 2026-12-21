"""The /v1/invoices endpoints."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from datetime import datetime

from .._page import Page
from .._params import InvoiceCreateParams, InvoiceListParams
from .._resources.invoice import Invoice
from ._base import Service, amounts, path


class InvoiceService(Service):
    """The /v1/invoices endpoints."""

    __slots__ = ()

    def create(self, params: InvoiceCreateParams, *, idempotency_key: str | None = None) -> Invoice:
        """Create an invoice, for a total or a list of items, and optionally email it to the customer. It names the customer by customer_name, customer_email or both, and one with neither raises a ValidationError on customer_name. Items can each carry a tax_rate, and the invoice a discount_percent or a discount_amount taken off them before tax. A datetime due_at is sent as its day, in its own time zone, and a datetime expires_at as that moment, in UTC."""
        body = amounts(params, amount=2, discount_percent=2, discount_amount=2)
        due_at = body.get("due_at")
        items = body.get("items")

        if isinstance(due_at, datetime):
            body["due_at"] = due_at.date()

        if isinstance(items, Sequence) and not isinstance(items, str | bytes | bytearray):
            body["items"] = [
                amounts(item, quantity=3, unit_amount=2, tax_rate=2) if isinstance(item, Mapping) else item
                for item in items
            ]

        return Invoice(self._request("POST", "/v1/invoices", body, idempotency_key))

    def retrieve(self, id: str) -> Invoice:
        """Retrieve an invoice by its id."""
        return Invoice(self._request("GET", path("/v1/invoices/%s", id)))

    def list(self, params: InvoiceListParams | None = None) -> Page[Invoice]:
        """List invoices, newest first."""
        return self._page("/v1/invoices", params, Invoice)

    def iterator(self, params: InvoiceListParams | None = None) -> Iterator[Invoice]:
        """Iterate over every invoice, newest first, fetching pages as they are reached."""
        yield from self.list(params).auto_paging_iterator()

    def send(self, id: str, *, idempotency_key: str | None = None) -> Invoice:
        """Email an open invoice, as a reminder if sent before. VeliraPay retries if the queue is unavailable. Missing email raises a ValidationError on customer_email. ConflictError (409) covers closed or expired invoices and payments on any quote, including partial payments, transfers awaiting confirmation and late transfers awaiting review."""
        return Invoice(self._request("POST", path("/v1/invoices/%s/send", id), None, idempotency_key))

    def void(self, id: str, *, idempotency_key: str | None = None) -> Invoice:
        """Void an open invoice so it can no longer be paid. One that is not open, or has a paid or underpaid charge or a transfer still confirming, raises a ConflictError."""
        return Invoice(self._request("POST", path("/v1/invoices/%s/void", id), None, idempotency_key))

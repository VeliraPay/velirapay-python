"""The models held to what the API and its webhooks send: fixtures/contract copies the server's Contract/corpus."""

from __future__ import annotations

import copy
import dataclasses
import json
import re
import unittest
from collections.abc import Callable, Mapping
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any

from velirapay import (
    Account,
    Activity,
    ApiKey,
    ApiResource,
    Charge,
    Coupon,
    Event,
    Invitation,
    Invoice,
    Member,
    Overview,
    PaymentLink,
    Payout,
    PayoutAddress,
    PayoutSummary,
    RefundRequest,
    SupportedAsset,
    WebhookDelivery,
    WebhookEndpoint,
    WebhookEvent,
)

from .support import FIXTURES, fixture

FieldPath = tuple[str | int, ...]

# Fields no typed property stands for: "object", which the class gives, and the challenge, which challenge() reads.
UNTYPED = {"object", "data.challenge"}


def untyped(path: FieldPath) -> bool:
    """Whether the field is one no typed property stands for."""
    return str(path[-1]) in UNTYPED or ".".join(map(str, path)) in UNTYPED


def part(document: Mapping[str, Any], key: str) -> dict[str, Any]:
    """The data or the meta of an answer."""
    value = document.get(key)

    return value if isinstance(value, dict) else {}


# The model each file is read with, as a client of the library gets it; any other file is a webhook delivery.
MODELS: dict[str, Callable[[dict[str, Any]], object]] = {
    "account": lambda document: Account(part(document, "data"), part(document, "meta")),
    "overview": lambda document: Overview(part(document, "data"), part(document, "meta")),
    "activity": Activity,
    "api_key": ApiKey,
    "asset": SupportedAsset,
    "charge": Charge,
    "charge_created": Charge,
    "coupon": Coupon,
    "event": Event,
    "invitation": Invitation,
    "invoice": Invoice,
    "member": Member,
    "payment_link": PaymentLink,
    "payout": Payout,
    "payout_address": PayoutAddress,
    "payout_summary": PayoutSummary,
    "refund_request": RefundRequest,
    "webhook_delivery": WebhookDelivery,
    "webhook_endpoint": lambda document: WebhookEndpoint(part(document, "data"), part(document, "meta")),
}


def read(name: str, document: dict[str, Any]) -> object:
    """Read a corpus file through its model."""
    model = MODELS.get(name)

    return WebhookEvent.from_payload(json.dumps(document)) if model is None else model(document)


def typed(value: object) -> object:
    """What a model's properties hold, at any depth, in a form two readings can be compared in."""
    if isinstance(value, ApiResource):
        names = {
            name
            for kind in type(value).__mro__
            for name, member in vars(kind).items()
            if isinstance(member, property) and not name.startswith("_")
        }

        return {name: typed(getattr(value, name)) for name in sorted(names)}

    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {field.name: typed(getattr(value, field.name)) for field in dataclasses.fields(value)}

    if isinstance(value, Mapping):
        return {key: typed(item) for key, item in value.items()}

    if isinstance(value, list | tuple):
        return [typed(item) for item in value]

    if isinstance(value, date):
        return value.isoformat()

    if isinstance(value, Enum):
        return value.value

    if isinstance(value, Decimal):
        return str(value)

    return value


def leaves(value: object, path: FieldPath = ()) -> list[FieldPath]:
    """The path of every field that holds a value, None, or an empty list or object."""
    if isinstance(value, dict) and value:
        return [leaf for key, item in value.items() for leaf in leaves(item, (*path, key))]

    if isinstance(value, list) and value:
        return [leaf for index, item in enumerate(value) for leaf in leaves(item, (*path, index))]

    return [path]


def at(document: dict[str, Any], path: FieldPath) -> Any:
    """The value of one field."""
    value: Any = document

    for key in path:
        value = value[key]

    return value


def others(value: object) -> list[object]:
    """Values of the same kind as a field's, which a model cannot mistake for its own; for None or empty, every kind."""
    if value is None:
        return ["text", "2027-01-01T00:00:00Z", "1.5", 7, True, {"key": "text"}, ["text"]]

    if isinstance(value, dict | list):
        return [[{}], ["text"], ["1.5"], {"key": "text"}]

    if isinstance(value, bool):
        return [not value]

    if isinstance(value, int | float):
        return [value + 1]

    if not isinstance(value, str):
        return []

    if re.match(r"\d{4}-\d{2}-\d{2}", value):
        return [f"{int(value[:4]) + 1}{value[4:]}"]

    return [re.sub(r"^(-?)", r"\g<1>1", value) if re.fullmatch(r"-?\d+(\.\d+)?", value) else f"{value}x"]


def changed(document: dict[str, Any], path: FieldPath, other: object) -> dict[str, Any]:
    """A copy of the document with one field given another value."""
    copied = copy.deepcopy(document)
    at(copied, path[:-1])[path[-1]] = other

    return copied


def unread(name: str, document: dict[str, Any], path: FieldPath) -> bool:
    """Whether no typed property of the model reads the field, whatever value it is given."""
    before = typed(read(name, document))

    return all(typed(read(name, changed(document, path, other))) == before for other in others(at(document, path)))


class ContractTest(unittest.TestCase):
    def test_a_created_charge_reports_that_its_payment_request_was_queued(self) -> None:
        charge = Charge(fixture("contract/charge_created"))

        self.assertIs(True, charge.payment_request_queued)

    def test_every_field_the_server_sends_reaches_a_typed_property(self) -> None:
        files = sorted((FIXTURES / "contract").glob("*.json"))
        self.assertNotEqual([], files)

        for file in files:
            with self.subTest(file.name):
                document = fixture(f"contract/{file.stem}")
                fields = [
                    ".".join(map(str, path))
                    for path in leaves(document)
                    if not untyped(path) and unread(file.stem, document, path)
                ]

                self.assertEqual([], fields, f"{file.name} has fields no typed property reads.")

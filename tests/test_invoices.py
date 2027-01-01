from __future__ import annotations

import unittest
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

from velirapay import FeePayer, Invoice, InvoiceCharge, InvoiceStatus

from .support import MockTransport, body, client, fixture, list_response, path_of, query_of


class InvoiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.http = MockTransport()

    def test_invoice_dates_require_valid_calendar_days_separators_and_offsets(self) -> None:
        invoice = Invoice(
            {
                "due_at": "2026-02-29",
                "paid_at": "2026-11-20X09:00:00Z",
                "expires_at": "2026-11-20T09:00:00+05:60",
                "voided_at": "2026-11-20T24:00:00Z",
            }
        )

        self.assertIsNone(invoice.due_at)
        self.assertIsNone(invoice.paid_at)
        self.assertIsNone(invoice.expires_at)
        self.assertIsNone(invoice.voided_at)

    def test_invoice_times_are_returned_in_utc_with_or_without_an_offset(self) -> None:
        invoice = Invoice(
            {
                "due_at": "2028-02-29",
                "created_at": "2028-02-28 09:00:00",
                "sent_at": "2028-02-28T15:15:00.123456+05:30",
            }
        )

        self.assertEqual(date(2028, 2, 29), invoice.due_at)
        self.assertEqual(datetime(2028, 2, 28, 9, tzinfo=UTC), invoice.created_at)
        self.assertEqual(datetime(2028, 2, 28, 9, 45, 0, 123456, tzinfo=UTC), invoice.sent_at)
        assert invoice.sent_at is not None
        self.assertIs(UTC, invoice.sent_at.tzinfo)

    def test_an_invoice_is_created_with_its_due_date_as_a_day(self) -> None:
        new_york = timezone(timedelta(hours=-4))

        for due_at in ("2026-10-15", date(2026, 10, 15), datetime(2026, 10, 15, 21, 30, tzinfo=new_york)):
            with self.subTest(due_at):
                self.http.json({"data": fixture("legacy_invoice")}, 201)

                invoice = client(self.http).invoices.create(
                    {
                        "customer_name": "Grace Hopper",
                        "customer_email": "grace@example.com",
                        "currency": "USD",
                        "items": [
                            {"description": "Consulting", "quantity": 10, "unit_amount": "100.00"},
                            {"description": "Hosting", "quantity": "2.5", "unit_amount": "100.00"},
                        ],
                        "due_at": due_at,
                        "success_url": "https://example.com/orders/1042",
                        "cancel_url": "https://example.com/checkout",
                        "send_email": True,
                    }
                )

                request = self.http.last_request()
                sent = body(request)
                self.assertEqual("POST", request.method)
                self.assertEqual("/v1/invoices", path_of(request))
                self.assertEqual("2026-10-15", sent["due_at"])
                self.assertIs(True, sent["send_email"])
                self.assertEqual("https://example.com/orders/1042", sent["success_url"])
                self.assertEqual("https://example.com/checkout", sent["cancel_url"])
                self.assertEqual("10", sent["items"][0]["quantity"])
                self.assertEqual("w7c2h5j9d3kx", invoice.id)

    def test_an_invoice_closes_at_a_moment_sent_in_utc_or_at_the_end_of_a_day(self) -> None:
        new_york = timezone(timedelta(hours=-4))

        for expires_at, sent in (
            (datetime(2026, 10, 31, 20, 0, tzinfo=new_york), "2026-11-01T00:00:00+00:00"),
            (date(2026, 10, 31), "2026-10-31"),
            ("2026-10-31T23:59:59+02:00", "2026-10-31T23:59:59+02:00"),
        ):
            with self.subTest(expires_at):
                self.http.json({"data": fixture("legacy_invoice")}, 201)

                client(self.http).invoices.create(
                    {
                        "customer_name": "Grace Hopper",
                        "customer_email": "grace@example.com",
                        "currency": "USD",
                        "amount": "1250.00",
                        "due_at": datetime(2026, 10, 15, 21, 30, tzinfo=new_york),
                        "expires_at": expires_at,
                        "success_message": "Thank you, your licence is on its way.",
                    }
                )

                request = body(self.http.last_request())
                self.assertEqual(sent, request["expires_at"])
                self.assertEqual("2026-10-15", request["due_at"])
                self.assertEqual("Thank you, your licence is on its way.", request["success_message"])

    def test_an_invoice_can_name_its_customer_by_a_name_or_an_email_alone(self) -> None:
        by_name = {**fixture("legacy_invoice"), "customer_name": "buyer_1042", "customer_email": None}
        by_email = {**fixture("legacy_invoice"), "customer_name": None}
        self.http.json({"data": by_name}, 201).json({"data": by_email}, 201)
        velirapay = client(self.http)

        invoice = velirapay.invoices.create({"customer_name": "buyer_1042", "currency": "USD", "amount": "1250.00"})

        self.assertEqual(
            {"customer_name": "buyer_1042", "currency": "USD", "amount": "1250.00"}, body(self.http.last_request())
        )
        self.assertEqual("buyer_1042", invoice.customer_name)
        self.assertIsNone(invoice.customer_email)

        invoice = velirapay.invoices.create(
            {"customer_name": None, "customer_email": "grace@example.com", "currency": "USD", "amount": "1250.00"}
        )

        self.assertEqual(
            {"customer_name": None, "customer_email": "grace@example.com", "currency": "USD", "amount": "1250.00"},
            body(self.http.last_request()),
        )
        self.assertIsNone(invoice.customer_name)
        self.assertEqual("grace@example.com", invoice.customer_email)

    def test_the_amounts_of_a_new_invoice_are_sent_as_decimal_strings(self) -> None:
        self.http.json({"data": fixture("legacy_invoice")}, 201).json({"data": fixture("legacy_invoice")}, 201)
        velirapay = client(self.http)

        velirapay.invoices.create(
            {
                "customer_name": "Grace Hopper",
                "customer_email": "grace@example.com",
                "currency": "USD",
                "amount": 1250.5,
            }
        )

        self.assertEqual("1250.5", body(self.http.last_request())["amount"])

        velirapay.invoices.create(
            {
                "customer_name": "Grace Hopper",
                "customer_email": "grace@example.com",
                "currency": "USD",
                "items": [{"description": "Consulting", "quantity": 2.5, "unit_amount": 99.9}],
            }
        )

        self.assertEqual(
            [{"description": "Consulting", "quantity": "2.5", "unit_amount": "99.9"}],
            body(self.http.last_request())["items"],
        )

    def test_decimal_quantities_keep_three_places_and_prices_keep_two(self) -> None:
        self.http.json({"data": fixture("legacy_invoice")}, 201)

        client(self.http).invoices.create(
            {
                "customer_email": "grace@example.com",
                "currency": "USD",
                "items": [
                    {"description": "Consulting", "quantity": Decimal("1.1250"), "unit_amount": Decimal("50.000")}
                ],
            }
        )

        self.assertEqual(
            [{"description": "Consulting", "quantity": "1.125", "unit_amount": "50.00"}],
            body(self.http.last_request())["items"],
        )

    def test_the_tax_rates_and_discount_of_a_new_invoice_are_sent_as_decimal_strings(self) -> None:
        self.http.json({"data": fixture("legacy_invoice")}, 201).json({"data": fixture("legacy_invoice")}, 201)
        velirapay = client(self.http)

        velirapay.invoices.create(
            {
                "customer_email": "grace@example.com",
                "currency": "USD",
                "items": [
                    {"description": "Consulting", "quantity": "10", "unit_amount": "100.00", "tax_rate": 20.0},
                    {"description": "Licence", "quantity": 1, "unit_amount": 250, "tax_rate": Decimal("5.50")},
                    {"description": "Hosting", "quantity": "2.5", "unit_amount": "100.00", "tax_rate": None},
                    {"description": "Support", "quantity": "1", "unit_amount": "50.00"},
                ],
                "discount_percent": 12.5,
            }
        )

        sent = body(self.http.last_request())
        self.assertEqual(
            [
                {"description": "Consulting", "quantity": "10", "unit_amount": "100.00", "tax_rate": "20"},
                {"description": "Licence", "quantity": "1", "unit_amount": "250", "tax_rate": "5.50"},
                {"description": "Hosting", "quantity": "2.5", "unit_amount": "100.00", "tax_rate": None},
                {"description": "Support", "quantity": "1", "unit_amount": "50.00"},
            ],
            sent["items"],
        )
        self.assertEqual("12.5", sent["discount_percent"])
        self.assertNotIn("discount_amount", sent)

        velirapay.invoices.create(
            {
                "customer_email": "grace@example.com",
                "currency": "USD",
                "items": [{"description": "Consulting", "quantity": "10", "unit_amount": "100.00"}],
                "discount_amount": Decimal("25.00"),
                "discount_percent": None,
            }
        )

        sent = body(self.http.last_request())
        self.assertEqual("25.00", sent["discount_amount"])
        self.assertIsNone(sent["discount_percent"])

    def test_an_invoice_with_a_discount_and_tax_reads_its_breakdown(self) -> None:
        attributes = fixture("legacy_invoice")
        attributes.update(
            amount="1305.00", subtotal="1250.00", discount="125.00", discount_percent="10.00", tax="180.00"
        )
        attributes["items"][0]["tax_rate"] = "20.00"
        self.http.json({"data": attributes})

        invoice = client(self.http).invoices.retrieve("w7c2h5j9d3kx")

        self.assertEqual("1305.00", invoice.amount)
        self.assertEqual("1250.00", invoice.subtotal)
        self.assertEqual("125.00", invoice.discount)
        self.assertEqual("10.00", invoice.discount_percent)
        self.assertEqual("180.00", invoice.tax)
        self.assertEqual("20.00", invoice.items[0].tax_rate)
        self.assertEqual("1000.00", invoice.items[0].total)
        self.assertIsNone(invoice.items[1].tax_rate)

    def test_an_invoice_without_a_breakdown_or_sent_before_it_reads_it_as_none(self) -> None:
        older = fixture("legacy_invoice")
        for key in ("subtotal", "discount", "discount_percent", "tax"):
            del older[key]
        for item in older["items"]:
            del item["tax_rate"]

        for label, attributes in (("null", fixture("legacy_invoice")), ("absent", older)):
            with self.subTest(label):
                invoice = Invoice(attributes)

                self.assertIsNone(invoice.subtotal)
                self.assertIsNone(invoice.discount)
                self.assertIsNone(invoice.discount_percent)
                self.assertIsNone(invoice.tax)
                self.assertEqual([None, None], [item.tax_rate for item in invoice.items])

    def test_an_invoice_is_created_with_billing_details(self) -> None:
        self.http.json({"data": fixture("legacy_invoice")}, 201)
        details = {
            "customer_name": "Grace Hopper",
            "customer_business_name": "Hopper Computing",
            "customer_tax_id": "DE123456789",
            "customer_address": {
                "line1": "1 Infinite Loop",
                "city": "Austin",
                "postal_code": "78701",
                "state": "TX",
                "country": "US",
            },
            "collect_billing_details": True,
        }

        invoice = client(self.http).invoices.create({"currency": "USD", "amount": "99.99", **details})  # type: ignore[typeddict-item]

        self.assertEqual({"currency": "USD", "amount": "99.99", **details}, body(self.http.last_request()))
        self.assertEqual("Hopper Computing", invoice.customer_business_name)
        self.assertEqual("DE123456789", invoice.customer_tax_id)
        address = invoice.customer_address
        assert address is not None
        self.assertEqual("1 Infinite Loop", address.line1)
        self.assertEqual("78701", address.postal_code)
        self.assertEqual("US", address.country)
        self.assertTrue(invoice.collect_billing_details)

    def test_the_address_read_from_one_invoice_is_sent_with_another(self) -> None:
        address = {"line1": "1 High Street", "city": "London", "postal_code": "N1 9GU", "country": "GB"}
        invoice = Invoice({**fixture("legacy_invoice"), "customer_address": address})
        self.http.json({"data": fixture("legacy_invoice")}, 201)

        client(self.http).invoices.create(
            {
                "customer_name": "Ada",
                "currency": "EUR",
                "amount": "10.00",
                "customer_address": invoice.customer_address,
            }
        )

        self.assertEqual(address, body(self.http.last_request())["customer_address"])

    def test_an_invoice_without_billing_details_reads_them_as_none_and_off(self) -> None:
        attributes = fixture("legacy_invoice")
        for key in ("customer_business_name", "customer_tax_id", "customer_address", "collect_billing_details"):
            del attributes[key]

        invoice = Invoice(attributes)

        self.assertIsNone(invoice.customer_business_name)
        self.assertIsNone(invoice.customer_tax_id)
        self.assertIsNone(invoice.customer_address)
        self.assertFalse(invoice.collect_billing_details)

    def test_an_invoice_is_created_with_its_customer_paying_the_processing_fee(self) -> None:
        self.http.json({"data": {**fixture("legacy_invoice"), "processing_fee_paid_by": "customer"}}, 201)

        invoice = client(self.http).invoices.create(
            {
                "customer_email": "grace@example.com",
                "currency": "USD",
                "amount": "99.99",
                "processing_fee_paid_by": FeePayer.CUSTOMER,
            }
        )

        self.assertEqual(
            {
                "customer_email": "grace@example.com",
                "currency": "USD",
                "amount": "99.99",
                "processing_fee_paid_by": "customer",
            },
            body(self.http.last_request()),
        )
        self.assertEqual(FeePayer.CUSTOMER, invoice.processing_fee_paid_by)

    def test_an_invoice_that_does_not_say_who_pays_the_processing_fee_reads_it_as_none(self) -> None:
        older = fixture("legacy_invoice")
        self.assertNotIn("processing_fee_paid_by", older)

        for label, attributes in (("null", {**older, "processing_fee_paid_by": None}), ("absent", older)):
            with self.subTest(label):
                self.assertIsNone(Invoice(attributes).processing_fee_paid_by)

    def test_an_invoice_is_read_into_typed_attributes(self) -> None:
        self.http.json({"data": fixture("legacy_invoice")})

        invoice = client(self.http).invoices.retrieve("w7c2h5j9d3kx")

        self.assertEqual("/v1/invoices/w7c2h5j9d3kx", path_of(self.http.last_request()))
        self.assertEqual("INV-0042", invoice.number)
        self.assertEqual(InvoiceStatus.OPEN, invoice.status)
        self.assertTrue(invoice.is_open())
        self.assertIs(False, invoice.overdue)
        self.assertEqual("Grace Hopper", invoice.customer_name)
        self.assertEqual("grace@example.com", invoice.customer_email)
        self.assertEqual("Thanks for your business.", invoice.memo)
        self.assertEqual("1250.00", invoice.amount)
        self.assertEqual("USD", invoice.currency)
        self.assertEqual(2, len(invoice.items))
        self.assertEqual("2.5", invoice.items[1].quantity)
        self.assertEqual("100.00", invoice.items[1].unit_amount)
        self.assertEqual("250.00", invoice.items[1].total)
        self.assertEqual(date(2026, 10, 15), invoice.due_at)
        self.assertEqual(datetime(2026, 10, 31, 23, 59, 59, tzinfo=UTC), invoice.expires_at)
        self.assertEqual("https://velirapay.com/i/w7c2h5j9d3kx", invoice.hosted_url)
        self.assertEqual("https://velirapay.com/i/w7c2h5j9d3kx/document", invoice.document_url)
        self.assertEqual("https://example.com/orders/1042", invoice.success_url)
        self.assertIsNone(invoice.cancel_url)
        self.assertEqual("Thank you, your licence is on its way.", invoice.success_message)
        self.assertEqual([InvoiceCharge(id="m2q7w4e9r1ty", status="expired", asset="ETH")], invoice.charges)
        self.assertEqual(datetime(2026, 9, 21, 8, 0, tzinfo=UTC), invoice.sent_at)
        self.assertIsNone(invoice.paid_at)

    def test_an_invoice_is_sent_and_voided(self) -> None:
        self.http.json({"data": fixture("legacy_invoice")}).json(
            {"data": {**fixture("legacy_invoice"), "status": "void"}}
        )
        velirapay = client(self.http)

        velirapay.invoices.send("w7c2h5j9d3kx")

        self.assertEqual("POST", self.http.last_request().method)
        self.assertEqual("/v1/invoices/w7c2h5j9d3kx/send", path_of(self.http.last_request()))

        invoice = velirapay.invoices.void("w7c2h5j9d3kx")

        self.assertEqual("POST", self.http.last_request().method)
        self.assertEqual("/v1/invoices/w7c2h5j9d3kx/void", path_of(self.http.last_request()))
        self.assertTrue(invoice.is_void())

    def test_invoices_are_listed_by_status_and_overdue_ones_on_their_own(self) -> None:
        self.http.json(list_response([fixture("legacy_invoice")])).json(list_response([]))
        velirapay = client(self.http)

        page = velirapay.invoices.list({"status": InvoiceStatus.OPEN})

        self.assertEqual({"status": "open"}, query_of(self.http.last_request()))
        self.assertIsInstance(page.data[0], Invoice)

        velirapay.invoices.list({"overdue": True, "search": "grace@example.com"})

        self.assertEqual({"overdue": "1", "search": "grace@example.com"}, query_of(self.http.last_request()))
        self.assertIn("search=grace%40example.com", self.http.last_request().url)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest
from datetime import UTC, datetime
from decimal import Decimal

from velirapay import Asset, CheckoutQuestion, FeePayer, PaymentLink, PricingType, QuestionType

from .support import MockTransport, body, client, fixture, list_response, path_of, query_of


class PaymentLinkTest(unittest.TestCase):
    def setUp(self) -> None:
        self.http = MockTransport()

    def test_a_payment_link_is_created_with_enums_and_dates_converted(self) -> None:
        self.http.json({"data": fixture("payment_link")}, 201)

        link = client(self.http).payment_links.create(
            {
                "title": "Tip jar",
                "pricing_type": PricingType.OPEN,
                "currency": "USD",
                "suggested_amounts": ["5.00", "10.00", "25.00"],
                "accepted_assets": [Asset.BTC, "ETH"],
                "custom_fields": [{"label": "Message", "required": False}],
                "expires_at": datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC),
            }
        )

        request = self.http.last_request()
        self.assertEqual("POST", request.method)
        self.assertEqual("/v1/payment-links", path_of(request))
        self.assertEqual(
            {
                "title": "Tip jar",
                "pricing_type": "open",
                "currency": "USD",
                "suggested_amounts": ["5.00", "10.00", "25.00"],
                "accepted_assets": ["BTC", "ETH"],
                "custom_fields": [{"label": "Message", "required": False}],
                "expires_at": "2026-12-31T23:59:59+00:00",
            },
            body(request),
        )
        self.assertEqual("p4n8r2t6y1ua", link.id)

    def test_the_prices_of_a_payment_link_are_sent_as_decimal_strings(self) -> None:
        self.http.json({"data": fixture("payment_link")}, 201).json({"data": fixture("payment_link")})
        velirapay = client(self.http)

        velirapay.payment_links.create(
            {
                "title": "Tip jar",
                "pricing_type": PricingType.OPEN,
                "currency": "USD",
                "suggested_amounts": [5, 10.5, "25.00", Decimal("35.500")],
                "min_amount": 1.0,
                "max_amount": 500,
            }
        )

        sent = body(self.http.last_request())
        self.assertEqual(["5", "10.5", "25.00", "35.50"], sent["suggested_amounts"])
        self.assertEqual("1", sent["min_amount"])
        self.assertEqual("500", sent["max_amount"])

        velirapay.payment_links.update("p4n8r2t6y1ua", {"pricing_type": PricingType.FIXED, "amount": 19.99})

        self.assertEqual({"pricing_type": "fixed", "amount": "19.99"}, body(self.http.last_request()))

    def test_typed_questions_are_sent_with_their_settings(self) -> None:
        self.http.json({"data": fixture("payment_link")}, 201).json({"data": fixture("payment_link")})
        velirapay = client(self.http)

        velirapay.payment_links.create(
            {
                "title": "Tip jar",
                "pricing_type": PricingType.OPEN,
                "currency": "USD",
                "custom_fields": [
                    {"label": "Plan", "type": QuestionType.SELECT, "required": True, "options": ["Monthly", "Yearly"]},
                    {
                        "label": "Order number",
                        "type": "text",
                        "pattern": "ORD-[0-9]{6}",
                        "pattern_hint": "Write it as ORD-123456.",
                    },
                    {"label": "Message"},
                ],
            }
        )

        self.assertEqual(
            [
                {"label": "Plan", "type": "select", "required": True, "options": ["Monthly", "Yearly"]},
                {
                    "label": "Order number",
                    "type": "text",
                    "pattern": "ORD-[0-9]{6}",
                    "pattern_hint": "Write it as ORD-123456.",
                },
                {"label": "Message"},
            ],
            body(self.http.last_request())["custom_fields"],
        )

        velirapay.payment_links.update(
            "p4n8r2t6y1ua",
            {"custom_fields": [{"label": "Seats", "type": QuestionType.NUMBER, "min": "1", "max": "20"}]},
        )

        self.assertEqual(
            {"custom_fields": [{"label": "Seats", "type": "number", "min": "1", "max": "20"}]},
            body(self.http.last_request()),
        )

    def test_the_questions_read_from_a_link_are_sent_back_beside_a_new_one(self) -> None:
        questions = [
            {
                "label": "Size",
                "type": "select",
                "required": True,
                "placeholder": None,
                "help": "See the size guide.",
                "options": ["S", "M"],
                "min": None,
                "max": None,
                "pattern": None,
                "pattern_hint": None,
            },
            {
                "label": "Order number",
                "type": "text",
                "required": False,
                "placeholder": "AB-1042",
                "help": None,
                "options": None,
                "min": "4",
                "max": "12",
                "pattern": "[A-Z]{2}-[0-9]+",
                "pattern_hint": "Two letters, a dash and digits.",
            },
        ]
        self.http.json({"data": {**fixture("payment_link"), "custom_fields": questions}})
        self.http.json({"data": fixture("payment_link")})
        velirapay = client(self.http)

        link = velirapay.payment_links.retrieve("p4n8r2t6y1ua")
        velirapay.payment_links.update(link.id, {"custom_fields": [*link.custom_fields, {"label": "Gift note"}]})

        self.assertEqual({"custom_fields": [*questions, {"label": "Gift note"}]}, body(self.http.last_request()))

    def test_a_question_saved_before_types_reads_as_short_text(self) -> None:
        self.http.json(
            {"data": {**fixture("payment_link"), "custom_fields": [{"label": "Message", "required": False}]}}
        )

        link = client(self.http).payment_links.retrieve("p4n8r2t6y1ua")

        self.assertEqual([CheckoutQuestion(label="Message", required=False)], link.custom_fields)
        self.assertEqual("text", link.custom_fields[0].type)
        self.assertIsNone(link.custom_fields[0].options)
        self.assertIsNone(link.custom_fields[0].pattern_hint)

    def test_a_payment_link_is_read_into_typed_attributes(self) -> None:
        self.http.json({"data": fixture("payment_link")})

        link = client(self.http).payment_links.retrieve("p4n8r2t6y1ua")

        self.assertEqual("/v1/payment-links/p4n8r2t6y1ua", path_of(self.http.last_request()))
        self.assertEqual("Tip jar", link.title)
        self.assertEqual("Support the project.", link.description)
        self.assertEqual(PricingType.OPEN, link.pricing_type)
        self.assertFalse(link.has_fixed_amount())
        self.assertIsNone(link.amount)
        self.assertEqual(["5.00", "10.00", "25.00"], link.suggested_amounts)
        self.assertEqual("1.00", link.min_amount)
        self.assertEqual("500.00", link.max_amount)
        self.assertIsNone(link.accepted_assets)
        self.assertTrue(link.is_active())
        self.assertEqual("https://example.com/thanks", link.success_url)
        self.assertTrue(link.collect_name)
        self.assertFalse(link.require_email)
        self.assertEqual(
            [
                CheckoutQuestion(
                    label="Message", required=False, type="textarea", placeholder="Say something nice", max="500"
                ),
                CheckoutQuestion(
                    label="Plan",
                    required=True,
                    type="select",
                    help="You can change it later.",
                    options=["Monthly", "Yearly"],
                ),
            ],
            link.custom_fields,
        )
        self.assertEqual("Thank you!", link.success_message)
        self.assertIsNone(link.expires_at)
        self.assertTrue(link.collect_billing_details)
        self.assertEqual(100, link.max_payments)
        self.assertTrue(link.accepting_payments)
        self.assertEqual(12, link.views_count)
        self.assertEqual("https://velirapay.com/pay/p4n8r2t6y1ua", link.checkout_url)
        self.assertEqual(datetime(2026, 9, 2, 8, 30, tzinfo=UTC), link.updated_at)

    def test_a_payment_link_is_updated_with_none_sent_as_null(self) -> None:
        self.http.json({"data": {**fixture("payment_link"), "title": "Coffee"}})

        link = client(self.http).payment_links.update("p4n8r2t6y1ua", {"title": "Coffee", "accepted_assets": None})

        request = self.http.last_request()
        self.assertEqual("PATCH", request.method)
        self.assertEqual("/v1/payment-links/p4n8r2t6y1ua", path_of(request))
        self.assertEqual({"title": "Coffee", "accepted_assets": None}, body(request))
        self.assertEqual("Coffee", link.title)

    def test_a_payment_link_asks_for_billing_details_when_told_to(self) -> None:
        self.http.json({"data": fixture("payment_link")}, 201)
        self.http.json({"data": fixture("payment_link")})

        links = client(self.http).payment_links
        link = links.create(
            {
                "title": "Pro plan",
                "pricing_type": PricingType.FIXED,
                "currency": "USD",
                "amount": "10.00",
                "collect_billing_details": True,
            }
        )
        self.assertIs(True, body(self.http.last_request())["collect_billing_details"])
        self.assertTrue(link.collect_billing_details)

        links.update("p4n8r2t6y1ua", {"collect_billing_details": False})
        self.assertEqual({"collect_billing_details": False}, body(self.http.last_request()))

    def test_a_payment_link_saved_before_billing_details_reads_them_as_off(self) -> None:
        attributes = fixture("payment_link")
        del attributes["collect_billing_details"]

        self.assertFalse(PaymentLink(attributes).collect_billing_details)

    def test_a_payment_link_has_its_customers_pay_the_processing_fee_when_told_to(self) -> None:
        self.http.json({"data": {**fixture("payment_link"), "processing_fee_paid_by": "customer"}}, 201)
        self.http.json({"data": {**fixture("payment_link"), "processing_fee_paid_by": None}})

        links = client(self.http).payment_links
        link = links.create(
            {
                "title": "Pro plan",
                "pricing_type": PricingType.FIXED,
                "currency": "USD",
                "amount": "10.00",
                "processing_fee_paid_by": FeePayer.CUSTOMER,
            }
        )
        self.assertEqual("customer", body(self.http.last_request())["processing_fee_paid_by"])
        self.assertEqual(FeePayer.CUSTOMER, link.processing_fee_paid_by)

        updated = links.update("p4n8r2t6y1ua", {"processing_fee_paid_by": None})
        self.assertEqual(b'{"processing_fee_paid_by":null}', self.http.last_request().body)
        self.assertIsNone(updated.processing_fee_paid_by)

    def test_a_payment_link_that_does_not_say_who_pays_the_processing_fee_reads_it_as_none(self) -> None:
        attributes = fixture("payment_link")
        self.assertNotIn("processing_fee_paid_by", attributes)

        self.assertIsNone(PaymentLink(attributes).processing_fee_paid_by)

    def test_a_payment_link_is_archived_and_restored(self) -> None:
        self.http.json({"data": {**fixture("payment_link"), "status": "archived"}}).json(
            {"data": fixture("payment_link")}
        )
        velirapay = client(self.http)

        archived = velirapay.payment_links.archive("p4n8r2t6y1ua")

        self.assertEqual("POST", self.http.last_request().method)
        self.assertEqual("/v1/payment-links/p4n8r2t6y1ua/archive", path_of(self.http.last_request()))
        self.assertTrue(archived.is_archived())

        restored = velirapay.payment_links.restore("p4n8r2t6y1ua")

        self.assertEqual("DELETE", self.http.last_request().method)
        self.assertEqual("/v1/payment-links/p4n8r2t6y1ua/archive", path_of(self.http.last_request()))
        self.assertTrue(restored.is_active())

    def test_payment_links_are_listed(self) -> None:
        self.http.json(list_response([fixture("payment_link")]))

        page = client(self.http).payment_links.list({"per_page": 10})

        self.assertEqual({"per_page": "10"}, query_of(self.http.last_request()))
        self.assertIsInstance(page.data[0], PaymentLink)


if __name__ == "__main__":
    unittest.main()

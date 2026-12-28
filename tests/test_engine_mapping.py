import unittest

from api.engine import infer, recommend, transform, validate
from api.engine_mapping import suggest


class MappingTests(unittest.TestCase):
    def test_customer(self):
        before = dict(customer_id=10, customer_name=" A   B ", phone_number="+1 123",
                      created_at_utc="2026-01-05T01:02:03Z", price_in_paise=345,
                      street_address=" a  b ", order_status="pending")
        expected = dict(clientId="10", fullName="A B", contactNumber="+1 123",
                        registrationDate="2026-01-05", price_in_rupees="3.45",
                        address="a b", orderStatus="PENDING")
        for source_key in ("customer_id", "client_identifier"):
            before[source_key] = before.pop("customer_id")
            a, b = infer([before]), infer([expected])
            rules = recommend(a, b)
            self.assertEqual(validate(rules, a, b), [])
            self.assertEqual(transform(before, rules, b), expected)

    def test_finance(self):
        before = dict(transaction_id=" tx-020 ", account_id=122, amount_in_cents=125090,
                      payment_date="2025-12-24T12:30:00+05:30", payment_status="posted")
        expected = dict(transactionId="TX-020", accountNumber="122", amount="1250.90",
                        settledAt="2025-12-24T07:00:00Z", status="posted")
        a, b = infer([before]), infer([expected])
        rules = recommend(a, b)
        self.assertEqual(validate(rules, a, b), [])
        self.assertEqual(transform(before, rules, b), expected)

    def test_abstain(self):
        a = infer([dict(customer_id=1, buyer_id=2)])
        b = infer([dict(clientId="3")])
        self.assertEqual(recommend(a, b), [])
        self.assertEqual(suggest(a, b, "exact"), [])
        a = [dict(name="id", type="integer", description="Invoice ID")]
        b = [dict(name="id", type="string", description="Customer ID")]
        self.assertEqual(recommend(a, b), [])

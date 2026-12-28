"""Manually labelled synthetic schema tasks. No import from the matcher."""
from datetime import datetime, timedelta, timezone


def field(name, dtype="string", **extra):
    return dict(name=name, type=dtype, required=True) | extra


def mappings():
    tests = []

    def case(category, source, target, value, output, src="string", dst="string", *,
             distractor="sync_batch", abstain=False, descriptions=("", "")):
        left = [field(source, src, description=descriptions[0], sample=value)]
        if distractor:
            left.append(field(distractor, sample="opaque"))
        if len(tests) % 2:
            left.reverse()
        tests.append(dict(
            id=f"M{len(tests)+1:03d}", category=category, source=left,
            target=field(target, dst, description=descriptions[1]),
            label=None if abstain else source, expected=output,
        ))

    for name in ("routing_code", "country_of_origin", "sessionKey", "tax_region", "item_class",
                 "catalogCode", "reference_time", "event_label", "deliveryNote", "postal_zone",
                 "channel", "billingPeriod", "campaign_key", "operator_role", "queue_alias",
                 "customerEmail", "unitSymbol", "iso_4217"):
        case("exact", name, name, "K2", "K2", distractor="old_" + name)
    for source, target in (
        ("buyer_ref", "consumerId"), ("patron_uid", "purchaserReference"),
        ("display_name", "name"), ("company_name", "organizationName"),
        ("business_id", "organisationKey"), ("mobile", "telephone"),
        ("phone", "cell"), ("mail", "emailAddress"), ("zip_code", "postalCode"),
        ("postcode", "zip"), ("nation", "country"), ("product_qty", "itemCount"),
        ("acct_no", "accountId"), ("registered_on", "signup_date"),
        ("stage", "status"), ("txn_ref", "transactionKey"),
        ("units", "quantity"), ("total", "charge"), ("cost", "amount"),
        ("businessAddress", "organizationStreet"), ("supplier_qty", "supplier_units"),
        ("customer_surname", "familyName"), ("delivery_zip", "shippingPostalCode"),
        ("given_name", "forename"),
    ):
        case("semantic", source, target, "ABC", "ABC", distractor="warehouse_code")
    for root in ("billing", "shipping", "profile", "office", "branch",
                 "team", "location", "recipient", "retailer", "employer"):
        case("nested", f"{root}.mobile", f"{root}.tel", "+12", "+12",
             distractor="other.phone")
    for i, name in enumerate(("batch", "invoice", "tax", "event", "audit",
                              "depot", "line", "operator", "department", "vendor")):
        if i % 2:
            case("conversion", name + "_id", name + "Id", "207", 207, "string", "integer")
        else:
            case("conversion", name + "_id", name + "Id", 207, "207", "integer", "string")
    for i, (name, minor, major) in enumerate((
        ("subtotal", "cents", "dollars"), ("fee", "paise", "rupees"),
        ("freight", "cents", "dollars"), ("refund", "paise", "rupees"),
        ("discount", "cents", "dollars"), ("credit", "paise", "rupees"),
        ("debit", "cents", "dollars"), ("commission", "paise", "rupees"),
        ("tax", "cents", "dollars"), ("premium", "paise", "rupees"),
    )):
        if i % 2:
            case("unit", f"{name}_{major}", f"{name}_{minor}", "-10.07", -1007, "string", "integer")
        else:
            case("unit", f"{name}_{minor}", f"{name}_{major}", 12345, "123.45", "integer", "string")
    for i, prefix in enumerate(("event", "posted", "sale", "effective", "due", "issued",
                                "expiration", "authorized")):
        offset = timezone(timedelta(minutes=(330, -480, 0, 345, 60, 780, -180, -210)[i]))
        stamp = datetime(2024, 3, 1, 0, 45, tzinfo=offset)
        expected = stamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        case("timezone", prefix + "_time", prefix + "At", stamp.isoformat(), expected,
             "string", "datetime")
    entities = ("shipment", "item", "batch", "file", "operator", "agent", "manager",
                "desk", "currency", "invoice")
    for entity in entities:
        case("omission", entity + "_category", entity + "_email", "BR", None, abstain=True)
        case("ambiguous", entity + "_phone", entity + "Mobile", "1234", None,
             distractor=entity + "_tel", abstain=True)
        case("misleading", entity + "_ref", entity + "_ref", "T", None, abstain=True,
             descriptions=("Supplier record identifier", "Customer record identifier"))
        case("incompatible", entity + "_detail", entity + "Detail", ["K"], None,
             "array", "integer", abstain=True)
    return tests


def drifts():
    tests = []
    for name in ("invoice", "archive", "shipment", "ledger", "branch", "department"):
        original = field(name + ".reference", "integer", sample=180)
        optional = field(name + ".notes", required=False)
        old = [original]

        def case(a, b, kind, severity):
            tests.append(dict(id=f"D{len(tests)+1:03d}", before=a, after=b,
                              kind=kind, severity=severity))

        case(old, [], "removed", "breaking")
        case(old, [original | dict(name=name + ".identifier")], "renamed", "breaking")
        case(old, [original | dict(type="string")], "type", "breaking")
        case(old, [original, field(name + ".code")], "added", "breaking")
        case(old, [original, optional], "added", "compatible")
        case(old, [original | dict(minimum=10)], "minimum", "breaking")
        case([original | dict(enum=[1, 2])], [original | dict(enum=[1])], "enum", "breaking")
        case(old, [original | dict(required=False)], "required", "warning")
        case(old, [original | dict(description="Document identifier")], "description", "info")
        case([original | dict(endpoint=f"GET /v1/{name}")], old, "endpoint", "breaking")
    return tests


def controls():
    return [
        dict(before=[field(name, sample="first")], after=[field(name, sample="second")])
        for name in ("guid", "team", "branch", "vehicle", "notes", "externalRef")
    ]

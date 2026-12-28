"""Explainable schema matching using lexical and business metadata."""
from difflib import SequenceMatcher
import re

from .engine_validation import check_rule

_GROUPS = (
    ("client", "customer", "buyer", "purchaser", "consumer", "patron"),
    ("id", "identifier", "key", "ref", "reference", "uid"),
    ("name", "fullname", "displayname"),
    ("mobile", "phone", "telephone", "tel", "cell", "contactnumber"),
    ("address", "streetaddress", "addressline", "street"),
    ("email", "mail", "emailaddress", "emailid"),
    ("postalcode", "zipcode", "zip", "postcode", "pincode"),
    ("registered", "created", "registration", "signup", "joined", "enrollment"),
    ("amount", "value", "total", "sum"),
    ("amount", "price", "cost", "charge"),
    ("status", "state", "stage"),
    ("transaction", "txn", "tx"),
    ("number", "no", "num", "nr"),
    ("product", "item", "sku"),
    ("organization", "organisation", "company", "business"),
    ("account", "acct"),
    ("paymentdate", "settledat", "paidat", "settlementdate", "paymenttime"),
    ("country", "nation"),
    ("units", "quantity", "qty", "count"),
    ("date", "at", "time", "timestamp", "on"),
    ("minor", "paise", "cents", "pence", "paisa"),
    ("major", "rupee", "rupees", "dollars"),
)
_ALIAS = {value: group[0] for group in _GROUPS for value in group}


def words(text):
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text[:300]).lower()
    return re.findall(r"[a-z0-9]+", words)


def signature(field):
    tokens = words(field["name"])
    compact = "".join(tokens)
    if compact in _ALIAS:
        keys = {_ALIAS[compact]}
    else:
        keys = {_ALIAS.get(t, t) for t in tokens} - {"in", "the", "utc", "of", "full", "local"}
    if "number" in keys and keys & {"mobile", "account", "transaction", "client", "order"}:
        keys.remove("number")
        if "mobile" not in keys:
            keys.add("id")
    if keys == {"contact", "number"}:
        keys = {"mobile"}
    if "registered" in keys:
        keys.discard("date")
    if "address" in keys:
        keys.discard("street")
    description = {_ALIAS.get(t, t) for t in words(str(field.get("description") or ""))}
    return compact, keys, description


def _score(a, b, left, right):
    sa, ka, da = left
    sb, kb, db = right
    if a["name"] == b["name"] or sa and sa == sb:
        score, reason = 98, "Matching field names"
    elif ka and ka == kb:
        score, reason = 92, "Equivalent business terms"
    elif ka - {"major", "minor"} == kb - {"major", "minor"} and ka & kb:
        score, reason = 93, "Equivalent quantity with different units"
    elif ka and kb and (ka < kb or kb < ka) and (ka & kb) - {"id", "date", "number"}:
        score, reason = 76, "Shared business attribute"
    elif "id" in ka & kb and (len(ka) == 1 or len(kb) == 1):
        score, reason = 60, "Identifier candidate, confirm entity"
    elif a.get("format") == b.get("format") == "email":
        score, reason = 72, "Matching email format"
    elif ka and kb and da and db and len(da & db) >= 2:
        score, reason = 68, "Shared description terms"
    elif sa and sb and min(len(sa), len(sb)) >= 5 and sa[:2] == sb[:2] and (
        SequenceMatcher(None, sa, sb).ratio() >= 0.86
    ):
        score, reason = 62, "Similar spelling, confirm meaning"
    else:
        return 0, ""
    if da and db:
        entities = {"account", "client", "invoice", "order", "transaction", "supplier", "product"}
        if da & entities and db & entities and not da & db & entities:
            return 0, ""
        if len(da & db) >= 2:
            score += 4
    if a.get("references") and b.get("references") and a["references"] != b["references"]:
        return 0, ""
    if a.get("primary") and b.get("primary"):
        score += 3
    if a.get("type") == b.get("type"):
        score += 2
    if a.get("sample") is not None and str(a["sample"]) == str(b.get("sample")):
        score += 3
    return min(100, score), reason


def _operation(a, b):
    _, left, _ = signature(a)
    _, right, _ = signature(b)
    if "minor" in left and "minor" not in right and right & {"amount", "major"}:
        return "minorToMajor", {}
    if "minor" in right and "minor" not in left and left & {"amount", "major"}:
        return "majorToMinor", {}
    if a.get("enum") and b.get("enum"):
        by_key = {str(v).casefold(): v for v in b["enum"]}
        pairs = {str(v): by_key[str(v).casefold()] for v in a["enum"]
                 if str(v).casefold() in by_key}
        if len(pairs) == len(a["enum"]):
            return "enum", {"map": pairs}
    if b["type"] in {"date", "datetime"} or b.get("format") in {"date", "date-time"}:
        op = "date" if b["type"] == "date" or b.get("format") == "date" else "datetime"
        return op, {}
    if a["type"] == b["type"] == "string":
        if {"id", "transaction"} <= right:
            return "upper", {}
        if "name" in right or "address" in right:
            return "normalize", {}
        if "status" in right and str(b.get("sample", "")).isupper():
            return "upper", {}
        if b.get("format") == "decimal":
            return "decimal", {}
    if a["type"] == b["type"]:
        return "copy", {}
    return b["type"], {}


def suggest(source, target, method="validated"):
    """Return at most one unambiguous source per target. Never auto-approve."""
    inputs = {f["name"]: f for f in source}
    outputs = {f["name"]: f for f in target}
    left = [signature(f) for f in source]
    result = []
    for b in target:
        candidates = []
        right = signature(b)
        for i, a in enumerate(source):
            if method == "exact":
                score = int(a["name"] == b["name"]) * 100
                reason = "Exact match"
            elif method == "fuzzy":
                score = round(100 * SequenceMatcher(None, left[i][0], right[0]).ratio())
                reason = "Fuzzy match"
            else:
                score, reason = _score(a, b, left[i], right)
            if score >= 60:
                candidates.append((score, i, reason))
        candidates.sort(reverse=True)
        if not candidates:
            continue
        score, idx, reason = candidates[0]
        if len(candidates) > 1 and score - candidates[1][0] < 5 and method == "validated":
            continue
        a = source[idx]
        op, params = _operation(a, b)
        rule = dict(source=a["name"], target=b["name"], op=op, params=params,
                    confidence=score, reason=reason)
        if method == "validated":
            try:
                check_rule(rule, inputs, outputs)
            except (ValueError, TypeError):
                continue
        result.append(rule)
    return result


def recommend(source_fields, target_fields, *, configured=False):
    if configured:
        from .engine_provider import configured_provider
        provider = configured_provider()
        if provider:
            pairs = provider.match(source_fields, target_fields)
            inputs = {f["name"]: f for f in source_fields}
            outputs = {f["name"]: f for f in target_fields}
            rules = []
            for pair in pairs:
                a, b = source_fields[pair["source"]], target_fields[pair["target"]]
                op, params = _operation(a, b)
                rule = dict(source=a["name"], target=b["name"], op=op, params=params,
                            confidence=pair["confidence"], reason="External model proposal")
                check_rule(rule, inputs, outputs)
                rules.append(rule)
            return rules
    return suggest(source_fields, target_fields)

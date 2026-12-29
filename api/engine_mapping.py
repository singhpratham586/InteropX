"""Explainable schema matching using lexical and business metadata."""
from difflib import SequenceMatcher
import re

from .engine_schema import _SENSITIVE
from .engine_validation import check_rule
from .store import Fault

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
_NO_MATRIX = object()
_ENTITIES = {"account", "client", "invoice", "order", "transaction", "supplier", "product"}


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
        if da & _ENTITIES and db & _ENTITIES and not da & db & _ENTITIES:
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


def _check_semantic(matrix, sources, targets):
    """Browser evidence is untrusted. A row describes one target in snapshot order."""
    if not 1 <= sources <= 200 or not 1 <= targets <= 200:
        raise Fault("On-device matching supports 1 to 200 fields per schema.")
    if type(matrix) is not list or len(matrix) != targets or any(
        type(row) is not list or len(row) != sources for row in matrix
    ):
        raise Fault("Similarity scores must match the current target and source fields.")
    if any(type(n) is not int or not 0 <= n <= 100 for row in matrix for n in row):
        raise Fault("Each similarity score must be an integer from 0 to 100.")


def _leader(row):
    """Measure separation before filtering. Never promote a runner-up by exclusion."""
    first, second = (sorted(row, reverse=True) + [0])[:2]
    if first >= 55 and first - second >= 8:
        return row.index(first)
    return None


def _conflict(a, b, left, right):
    if any(f.get("sensitive") or _SENSITIVE.search(f["name"]) for f in (a, b)):
        return True
    if a.get("references") and b.get("references") and a["references"] != b["references"]:
        return True
    _, ka, da = left
    _, kb, db = right
    # A shared "id" suffix cannot establish that two keys identify the same entity.
    if "id" in ka | kb and ka != kb:
        return True
    entities = _ENTITIES | {"employee", "vendor", "organization", "payment", "shipment"}
    for x, y in ((ka, kb), (da, db), (ka | da, kb | db)):
        if x & entities and y & entities and not x & y & entities:
            return True
    return False


def _compatible_evidence(a, b):
    """Embedding similarity alone cannot authorize an arbitrary type conversion."""
    start, end = a["type"], b["type"]
    if start in {"object", "array"} or end in {"object", "array"}:
        return False
    if a.get("enum") or b.get("enum"):
        if not a.get("enum") or not b.get("enum") or _operation(a, b)[0] != "enum":
            return False
    if {start, end} <= {"date", "datetime"}:
        return True
    if a.get("format") and b.get("format") and a["format"] != b["format"]:
        return False
    return start == end or (start == "integer" and end == "number")


def suggest(source, target, method="validated", *, semantic=_NO_MATRIX):
    """Return at most one unambiguous source per target. Never auto-approve."""
    if semantic is not _NO_MATRIX:
        _check_semantic(semantic, len(source), len(target))
    inputs = {f["name"]: f for f in source}
    outputs = {f["name"]: f for f in target}
    left = [signature(f) for f in source]
    result = []
    for j, b in enumerate(target):
        candidates = []
        right = signature(b)
        row = semantic[j] if semantic is not _NO_MATRIX and method == "validated" else None
        leader = _leader(row) if row is not None else None
        supplement = None
        for i, a in enumerate(source):
            if method == "exact":
                score = int(a["name"] == b["name"]) * 100
                reason = "Exact match"
            elif method == "fuzzy":
                score = round(100 * SequenceMatcher(None, left[i][0], right[0]).ratio())
                reason = "Fuzzy match"
            else:
                score, reason = _score(a, b, left[i], right)
                if row is not None:
                    if _conflict(a, b, left[i], right):
                        continue
                    if i == leader:
                        evidence = f"AI similarity {row[i]}% · "
                        if score >= 60:
                            reason = evidence + reason
                            if score < 90:
                                score = min(89, score + 6)
                        elif _compatible_evidence(a, b):
                            supplement = (min(85, row[i]), i, evidence + "Confirm business meaning")
            if score >= 60:
                candidates.append((score, i, reason))
        # A model-only match never displaces or obscures an existing rule candidate.
        if not candidates and supplement:
            candidates.append(supplement)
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


def recommend(source_fields, target_fields, *, configured=False, semantic=_NO_MATRIX):
    if semantic is not _NO_MATRIX:
        return suggest(source_fields, target_fields, semantic=semantic)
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

"""Bounded input parsers. No macro execution, formula evaluation or remote links."""
import base64
import csv
import io
import json
import math
import os
import re
import xml.etree.ElementTree as ET
import zipfile

from .store import Fault, dump

MAX_BYTES = int(os.getenv('INTEROPX_BYTES', '524288'))
MAX_ROWS = int(os.getenv('INTEROPX_ROWS', '200'))
PRIVATE = re.compile(r"password|passwd|authorization|secret|api_?key|access_?token|private_?key|credential|cookie", re.I)


def decode(data):
    def finite(number):
        n = float(number)
        if not math.isfinite(n) or ('.' in number and len(re.sub(r'\D', '', number)) > 15):
            raise Fault("Use strings for high-precision decimal amounts.")
        return n

    def pairs(items):
        result = dict(items)
        if len(items) != len(result):
            raise Fault("Duplicate JSON key.")
        return result

    try:
        return json.loads(data, parse_constant=finite, parse_float=finite, object_pairs_hook=pairs)
    except (RecursionError, ValueError):
        raise Fault("Invalid JSON.") from None


def check(value, level=0):
    if level > 8:
        raise Fault("Maximum nesting depth is 8.")
    if isinstance(value, dict):
        if len(value) > 80:
            raise Fault("Use up to 80 fields per object.")
        for key, item in value.items():
            if (not isinstance(key, str) or not 1 <= len(key) <= 100 or
                    key in {"__proto__", "constructor", "prototype"} or "." in key or
                    PRIVATE.search(key) or not key.isprintable()):
                raise Fault("Use short, unique field names without dots or credential fields.")
            check(item, level + 1)
    elif isinstance(value, list):
        if len(value) > MAX_ROWS:
            raise Fault(f"Maximum array length is {MAX_ROWS}.")
        for item in value:
            check(item, level + 1)
    elif isinstance(value, int) and abs(value) > 9007199254740991:
        raise Fault("Use strings for integers outside the browser's safe range.")
    elif isinstance(value, str) and len(value) > 8192:
        raise Fault("Cell exceeds 8192 characters.")


def records(data):
    items = data if isinstance(data, list) else [data]
    check(items)
    if not items or not all(isinstance(x, dict) and x for x in items):
        raise Fault("Provide an object or a nonempty list of record objects.")
    if len(dump(items).encode()) > MAX_BYTES:
        raise Fault("Record batch too large.")
    return items


def tabular(rows):
    header = next(rows, [])
    if not header or len(set(header)) != len(header) or not all(isinstance(v, str) and v.strip() for v in header):
        raise Fault("Include a unique, nonempty header row.")
    result = []
    for row in rows:
        if not row:
            continue
        if len(row) != len(header) or len(result) >= MAX_ROWS:
            raise Fault("Unexpected row length or too many rows.")
        result.append(dict(zip(header, row)))
    return result


def excel(data):
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(data, validate=True))) as book:
        if len(book.infolist()) > 256 or sum(item.file_size for item in book.infolist()) > MAX_BYTES * 10:
            raise Fault("Workbook exceeds expansion limit.")

        def xml(name):
            raw = book.read(name)
            if b'<!' in raw or b'\0' in raw:
                raise Fault("Unsupported XML declaration.")
            return ET.fromstring(raw)

        table = []
        if "xl/sharedStrings.xml" in book.namelist():
            table = [''.join(item.itertext()) for item in xml("xl/sharedStrings.xml")]
        width = 0
        for row in xml("xl/worksheets/sheet1.xml").iterfind(".//{*}row"):
            cells = []
            for cell in row.findall("{*}c"):
                if cell.find("{*}f") is not None:
                    raise Fault("Export formula results as values before importing.")
                col = 0
                for char in re.match(r"[A-Z]+", cell.attrib["r"])[0]:
                    col = col * 26 + ord(char) - 64
                if col > 80 or col <= len(cells):
                    raise Fault("Expected up to 80 ordered columns.")
                kind = cell.get("t", "n")
                raw = cell.findtext("{*}v")
                if kind == "inlineStr":
                    value = ''.join(cell.itertext())
                elif raw is None:
                    value = None
                elif kind == "s":
                    value = table[int(raw)]
                elif kind == "b":
                    value = raw == '1'
                elif kind == "n":
                    value = decode(raw)
                else:
                    value = raw
                cells.extend([None] * (col - len(cells) - 1))
                cells.append(value)
            if cells:
                width = width or len(cells)
                yield cells + [None] * (width - len(cells))


def parse(kind, data):
    if not isinstance(data, str) or len(data.encode()) > MAX_BYTES:
        raise Fault(f"Supply up to {MAX_BYTES} bytes of file content.")
    try:
        if kind == "csv":
            value = tabular(csv.reader(io.StringIO(data.lstrip('\ufeff')), strict=True))
        elif kind == "xlsx":
            value = tabular(excel(data))
        elif kind in {"json", "webhook"}:
            value = decode(data) if data else ([{"event_id": "evt-1"}] if kind == "webhook" else [])
        else:
            raise Fault("Unknown file type.")
        return records(value)
    except (ValueError, LookupError, TypeError, ET.ParseError, zipfile.BadZipFile, OSError, csv.Error, RuntimeError):
        raise Fault("Cannot parse that file.") from None

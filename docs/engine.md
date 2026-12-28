# Integration engine

Import the domain functions from `api.engine` at the project root. Run the unit
tests with `python -m unittest discover -s tests -p "test_engine*.py"`.

## Discovery

`infer(records)` examines up to 10,000 JSON objects with at most 500 distinct
leaf paths and 10 nested levels. A dot separates nested keys. Literal dots and
prototype keys are rejected. Null or absent values make a field optional.
Whole numbers mixed with decimals widen to number. Other mixed data use
string as a fallback type, leaving explicit conversion to mapping review.
ISO dates, timestamps, email and decimal strings carry format metadata.
Time values lacking an offset stay strings. A unique identifier in samples is
a key candidate, never proof of a database constraint. Connector metadata
should provide authoritative primary keys, foreign keys and enums.

Field examples omit common credential labels and array contents. Keep secrets
out of source records and redact at ingestion. Examples can contain personal
data and must only be shown to authorized workspace members.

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

## Typed transformations

Each rule binds a source path to a target path with an `op` and JSON object
`params`. Unrecognized keys, operators and target paths fail closed. The
interpreter accepts data only. Missing and null inputs pass through to the
required-field check unless handled by a default or condition.

| Operation | Parameters and behavior |
|---|---|
| copy, string, integer, boolean, number | Rename, stringify, lossless integral conversion, parse true/false or 1/0, JSON number |
| trim, upper, lower, normalize | Trim, trim with case change or collapse whitespace |
| decimal, minorToMajor, majorToMinor | Decimal string, 100-based monetary conversion to fixed two-place string or integer minor units |
| date, datetime | Convert to UTC ISO date or timestamp. Optional input format such as `%d/%m/%Y` and IANA timezone for naive timestamps, default UTC |
| enum | `{"map":{"P":"pending"}}` rejects unknown keys |
| condition, default | `{"equals":1,"then":"open","else":"closed"}` or `{"value":"unknown"}` |
| array | `{"op":"trim"}` applies a parameter-free operation to each element |
| split, merge | `{"separator":" ","index":0}` selects a segment. `{"fields":["last"],"separator":" "}` appends source fields |

Use strings at the ingestion boundary for money and identifiers beyond the
safe integer range of browser JSON. Binary floating point inputs may already
have lost precision before conversion. Conversions accept fixed point
notation with up to 38 integral and 20 fractional digits. Date conversion
rejects ambiguous local timestamps. Zone names outside UTC require an IANA
timezone database (system data or the optional tzdata package). Target checks
cover types, required fields, minimum and maximum values, length, array item
types, enums and selected formats. No arbitrary expressions or regex supplied
by the connector are executed.

## Validation

`validate(rules, source_fields, target_fields)` returns blocking diagnostics.
A recommendation or manual edit may only be compiled after resolving unknown
paths, target collisions, missing required targets, incompatible conversions,
invalid constant outputs, unknown parameters and incomplete enum maps.
Runtime checks apply to the actual converted values even after static review.

## Local matcher

`recommend(source_fields, target_fields)` compares normalized names, a business
glossary, types, descriptions, formats, relation hints and representative
values. A conflict in entity descriptions or reference metadata can override
an exact name. A score is a heuristic ranking from 0 to 100, not a calibrated
probability. Near ties remain unmapped for human review. The engine proposes
operators from units and type metadata, with explicit business conventions
for the seeded retail and payment contracts. Confirm local units, date formats
and source semantics before using the rules. No recommendation grants approval.

## Sandbox

`sandbox(records, mappings, source_fields, target_fields, scenario="normal")`
deep-copies the batch. No connector is opened. Each source value must satisfy
its contract. The seeded primary-key examples have one independently authored
reference pair per environment. Matching inputs must reproduce those expected
outputs. Other rows are checked against the output contract and a run-local
uniqueness assertion on primary keys, or on the full record without a key.
Coverage measures mapped targets divided by all targets. Failure scenarios
`timeout`, `partial`, `malformed`, `duplicate`, `missing` and `invalid` intentionally
inject faults. Timings use a monotonic clock and are not deterministic.

## Schema comparison

`compare(previous, current)` treats removals, required additions, type changes,
stricter bounds and enum removals as breaking. Optional additions and looser
numeric bounds are compatible. Added enum options may break downstream switch
statements, so they produce warnings. A rename is only proposed when matching
types and normalized terms or example values identify a unique pair. Ambiguous
moves remain separate removals and additions. Examples alone never trigger
drift. Endpoint, response and relationship comparisons require that metadata
to be present on the field snapshots. Detection does not modify active rules.

## Opt-in external recommendations

The default `INTEROPX_MAPPING_PROVIDER=local` runs the deterministic matcher.
For explicitly requested recommendations only, an administrator can set
`INTEROPX_MAPPING_PROVIDER=openai`, `INTEROPX_MAPPING_MODEL` (a Chat Completions
model with structured output support) and server-side `OPENAI_API_KEY`.
Keep this disabled for public demos. Enabling it can incur costs and transfers
field names, types, required and primary flags outside your environment.
Review names for sensitive data first. Samples and descriptions stay local.
The endpoint is fixed to api.openai.com with a 12-second socket timeout.
The adapter requests a [strict JSON schema](https://developers.openai.com/api/docs/guides/structured-outputs)
and separately checks the returned indices and confidence values. It rejects
unknown keys, repeated targets, missing or invalid output and refused requests.
Only local code chooses transformations. The default seed, repair and evaluation
paths do not contact a provider. Provider tests mock transport. No paid call
was used to validate this adapter.

## Contract boundaries

`transform(row, rules, target_fields, source_fields)` validates source constraints
before coercion and target constraints afterwards. Omitting the source argument
allows a free-form preview. A missing, null or empty parent object makes its
nested sample fields optional. Discovery rejects scalar/object collisions.
Boolean true and numeric one are distinct in enum checks and conditions.

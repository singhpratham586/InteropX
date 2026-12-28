# Demo profiles

A new account receives Retail Enterprise and Financial Services. Each contains five simulated endpoints and a proposed mapping. Retail has six customer records, integer-to-string identifiers, dates, currency in paise, address whitespace and status labels. Finance has six ledger rows, transaction normalization, account identifiers, exact minor units and timestamps with an explicit offset. Input, destination and auxiliary records are synthetic in both environments, including connectors labelled PostgreSQL or REST. Primary keys are explicitly marked on the fixtures.

The first record in a target connector describes its contract and is not a delivered record. Output is stored separately. Composite foreign keys bind both ends of each immutable mapping to snapshots in the same tenant.

# Offline evaluation corpus

`corpus.py` builds deterministic fixtures and labels without importing engine
logic. There are 120 two-candidate tasks with one required destination each.
For 80 tasks a named source and expected transformed value are supplied.
The other 40 require abstention due to missing, ambiguous, conflicting or
incompatible inputs. Source ordering alternates. There are 60 snapshot pairs
with one labelled change each and 6 negative controls with sample changes only.

The corpus uses ten categories, including 18 exact names, 24 semantic pairs,
10 nested paths, 10 conversions, 10 unit changes, 8 timezone cases and the
40 abstentions. It is a synthetic regression corpus. Repeated structural
templates are not statistically independent and the authors know the matcher
vocabulary. Do not interpret results as an independent customer benchmark.

## Reproduction and measured results

From the repository root, run `python -m benchmarks.run`. The command emits
JSON to standard output. [results.json](results.json) is one captured run on
CPython 3.13.5, Windows AMD64. Wall-clock timings vary with system load. The
evaluation uses local rules only, zero provider calls and zero inference spend.

| Method | Correct decisions / 120 | Required coverage | Unsupported proposals | Exact outputs / 80 |
|---|---:|---:|---:|---:|
| Exact names | 48 (40%) | 22.50% | 35.71% | 18 |
| Fuzzy matching | 61 (50.83%) | 67.50% | 37.93% | 54 |
| Semantic rules | 97 (80.83%) | 96.25% | 20.62% | 77 |
| Semantic + validation | 117 (97.50%) | 96.25% | 0% | 77 |

Accuracy includes correct abstentions. Required coverage divides proposals
on the 80 assignable tasks by 80. Unsupported rate divides proposals on the
40 unassignable tasks by all proposals. Output correctness requires selecting
the labelled source and producing the exact expected transformed value.
Times are milliseconds per task spent proposing matches and operators. The
four methods share operation selection. Fuzzy matching uses normalized
SequenceMatcher ratios with a 60% cutoff. The validated strategy checks
compatibility and declines close ties. It abstained on M040, M041 and M042,
which use unfamiliar surname, postal and given-name synonyms.

Drift detection flagged all 60 changes and got both kind and severity correct,
including 42 breaking changes. All six negative controls stayed clear.
Sandbox replay validated both seeded customer batches and blocked the two
replayed duplicate records. The replay metric covers in-memory simulation.
Durable delivery guarantees need separate runtime integration tests. These
results do not measure the optional external provider.

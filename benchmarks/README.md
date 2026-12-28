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

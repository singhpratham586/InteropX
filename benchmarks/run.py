"""Run with python -m benchmarks.run from the project root."""
import json
import platform
from time import perf_counter_ns

from api.engine_schema import infer
from api.engine_mapping import suggest
from api.engine_drift import compare
from api.engine_transform import read, transform, _write
from api.engine_sandbox import sandbox
from .corpus import mappings, drifts, controls


def percent(count, out_of):
    return round(100 * count / out_of, 2) if out_of else None


def evaluate(tasks, method, title):
    failures = []
    correct = proposed = covered = assignable = unsupported = converted = elapsed = 0
    for task in tasks:
        source, target, label = task["source"], task["target"], task["label"]
        started = perf_counter_ns()
        rules = suggest(source, [target], method)
        elapsed += perf_counter_ns() - started
        selected = rules[0]["source"] if rules else None
        proposed += bool(rules)
        correct += selected == label
        if label is not None:
            assignable += 1
            covered += bool(rules)
        if rules and label is None:
            unsupported += 1
        if selected != label:
            failures.append(task["id"])
        elif selected is not None:
            row = {}
            for field in source:
                _write(row, field["name"], field["sample"])
            try:
                output = transform(row, rules, [target])
            except ValueError:
                failures.append(task["id"])
            else:
                if read(output, target["name"]) == task["expected"]:
                    converted += 1
                else:
                    failures.append(task["id"])
    return dict(method=title, accuracy=percent(correct, len(tasks)), correct=correct,
                coverage=percent(covered, assignable), unsupported=percent(unsupported, proposed),
                transformation=percent(converted, assignable), ms=round(elapsed / len(tasks) / 1e6, 4),
                failures=failures)


def evaluate_drift():
    scenarios = drifts()
    detected = correct = critical = critical_detected = 0
    failures = []
    for case in scenarios:
        changes = compare(case["before"], case["after"])
        detected += bool(changes)
        if case["severity"] == "breaking":
            critical += 1
            critical_detected += any(d["severity"] == "breaking" for d in changes)
        if len(changes) == 1 and all(changes[0][k] == case[k] for k in ("kind", "severity")):
            correct += 1
        else:
            failures.append(case["id"])
    false_positives = sum(bool(compare(c["before"], c["after"])) for c in controls())
    return dict(total=len(scenarios), detected=detected, correct=correct, critical=critical,
                criticalDetected=critical_detected, failures=failures, controls=len(controls()),
                falsePositives=false_positives)


def replay():
    from api.catalog import fixtures
    passed = duplicates = 0
    for industry in ("retail", "finance"):
        a, b = fixtures(industry)[:2]
        rows = a[3]
        source, target = infer(rows), infer(b[3])
        source[0]["primary"] = target[0]["primary"] = True
        rules = suggest(source, target)
        passed += sandbox(rows, rules, source, target)["passed"]
        result = sandbox(rows, rules, source, target, "duplicate")
        duplicates += result["cases"][-1]["error"] == "Duplicate output blocked"
    return dict(total=2, passed=passed, duplicateBlocked=duplicates)


def run():
    tasks = mappings()
    rows = [evaluate(tasks, method, title) for method, title in (
        ("exact", "Exact names"), ("fuzzy", "Fuzzy matching"),
        ("semantic", "Semantic rules"), ("validated", "Semantic + validation"),
    )]
    return dict(total=len(tasks), rows=rows, drift=evaluate_drift(), replay=replay(),
                provider="Local rules", tokens=0, cost=0,
                environment=f"{platform.python_implementation()} {platform.python_version()} "
                            f"/ {platform.system()} {platform.machine()}")


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))

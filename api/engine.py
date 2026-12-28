"""InteropX domain API. All operations are independent of persistence."""
from .engine_schema import infer
from .engine_transform import transform
from .engine_validation import validate
from .engine_mapping import recommend
from .engine_sandbox import sandbox
from .engine_drift import compare


def benchmark():
    """Run the offline evaluation pipeline without contacting external models."""
    from benchmarks.run import run
    return run()


__all__ = ["infer", "transform", "validate", "recommend", "sandbox", "compare", "benchmark"]

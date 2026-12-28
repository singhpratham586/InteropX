"""InteropX domain API. All operations are independent of persistence."""
from .engine_schema import infer
from .engine_transform import transform

__all__ = ["infer", "transform"]

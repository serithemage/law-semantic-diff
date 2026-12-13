"""Public API for eligibility rules and semantic differences."""

from .engine import (
    compare,
    compare_predicates,
    compile_spec,
    predicate,
    verify_versions,
)
from .io import unique_keys

__all__ = [
    "compare",
    "compare_predicates",
    "compile_spec",
    "predicate",
    "unique_keys",
    "verify_versions",
]

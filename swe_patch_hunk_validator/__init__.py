"""SWE Patch Hunk Validator for unified git diff verification and dry-run application."""
from .core import (
    FilePatch,
    PatchHunk,
    PatchIssue,
    PatchValidationError,
    PatchValidationReport,
    parse_unified_diff,
    validate_and_apply_patch,
)

__version__ = "0.1.0"
__all__ = [
    "FilePatch",
    "PatchHunk",
    "PatchIssue",
    "PatchValidationError",
    "PatchValidationReport",
    "parse_unified_diff",
    "validate_and_apply_patch",
]

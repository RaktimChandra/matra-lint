"""Find code that breaks text written in Indian scripts."""

__version__ = "0.1.0"

from .rules import RULES  # noqa: E402
from .scanner import Finding, scan, scan_text  # noqa: E402

__all__ = ["RULES", "Finding", "scan", "scan_text", "__version__"]

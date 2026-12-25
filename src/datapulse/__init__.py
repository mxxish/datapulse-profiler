"""DataPulse Profiler: Zero-dependency data profiling, contract validation & drift detection."""

from .profiler import profile_csv, profile_rows, detect_drift, validate_contract, render_markdown_report

__version__ = "1.0.0"

__all__ = ["profile_csv", "profile_rows", "detect_drift", "validate_contract", "render_markdown_report"]

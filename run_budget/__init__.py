"""run-budget — hard ceilings enforced before an action runs."""

from .core import (
    EXIT_BREACH,
    EXIT_COMPLETED,
    EXIT_CONFIG,
    EXIT_FAILED,
    ConfigError,
    Limits,
    Report,
    Step,
    run,
)

__version__ = "0.1.0"

__all__ = [
    "EXIT_BREACH",
    "EXIT_COMPLETED",
    "EXIT_CONFIG",
    "EXIT_FAILED",
    "ConfigError",
    "Limits",
    "Report",
    "Step",
    "run",
    "__version__",
]
"""brandvoice-agent: reviews marketing copy against a brand guide."""

from .agent import BrandVoiceAgent, ReviewError
from .models import BrandGuide, Finding, ReviewResult, ToneMetrics
from .tools import banned_terms_check, claims_flag, parse_guide, tone_metrics

__version__ = "0.1.0"

__all__ = [
    "BrandVoiceAgent",
    "ReviewError",
    "BrandGuide",
    "Finding",
    "ReviewResult",
    "ToneMetrics",
    "parse_guide",
    "banned_terms_check",
    "tone_metrics",
    "claims_flag",
    "__version__",
]

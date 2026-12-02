"""Sprint 6 Module D: Fairness Evaluation of Scoring and Matching (US-19)."""

from app.nlp.fairness.evaluator import (
    DEFAULT_TOLERANCE,
    FAIRNESS_EVALUATOR_VERSION,
    PARITY_PAIRS,
    CategorySummary,
    FairnessEvaluator,
    FairnessReport,
    FairnessTestResult,
    MetricDifference,
    Metrics,
    evaluate_fairness,
)
from app.nlp.fairness.perturbations import (
    PERTURBATIONS,
    SCOPE_ALL,
    SCOPE_JOB_MATCH,
    SCOPE_NON_FORMATTING,
    Perturbation,
)

__all__ = [
    "DEFAULT_TOLERANCE",
    "FAIRNESS_EVALUATOR_VERSION",
    "PARITY_PAIRS",
    "PERTURBATIONS",
    "SCOPE_ALL",
    "SCOPE_JOB_MATCH",
    "SCOPE_NON_FORMATTING",
    "CategorySummary",
    "FairnessEvaluator",
    "FairnessReport",
    "FairnessTestResult",
    "MetricDifference",
    "Metrics",
    "Perturbation",
    "evaluate_fairness",
]

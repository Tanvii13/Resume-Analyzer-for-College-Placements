"""
Pydantic v2 contracts for Sprint 6 Module C: Responsible Use of Automated Results (US-18).

A `ResponsibleUseNotice` travels with every automated resume score and job-match result.
It says, in plain language:

- what the number measures and, explicitly, what it does NOT measure
  (student ability, potential, or the probability of being shortlisted or hired);
- which factors produced the result (explanation);
- the limitations that apply to this particular result;
- whether enough information was available to rely on the number at all;
- whether, and why, a person should review the result before it is used.

The notice is additive: existing score fields are unchanged, so older consumers keep working.
"""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

RESPONSIBLE_USE_VERSION = "6.0.0"


class _RUModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class ResultKind(str, Enum):
    RESUME_SCORE = "resume_score"
    JOB_MATCH = "job_match"
    OPPORTUNITY_RANKING = "opportunity_ranking"


class Audience(str, Enum):
    STUDENT = "student"
    STAFF = "staff"


class InformationSufficiency(str, Enum):
    """How much the automated number can be relied on, given the input it had."""

    SUFFICIENT = "sufficient"      # normal result
    LIMITED = "limited"            # usable, with stated caveats; review advised
    INSUFFICIENT = "insufficient"  # do not present the number as an assessment


class FactorEffect(str, Enum):
    RAISED = "raised"
    LOWERED = "lowered"


class FactorExplanation(_RUModel):
    factor: str = Field(..., description="Human-readable name of the score factor")
    effect: FactorEffect
    score: float | None = Field(None, ge=0.0)
    max_score: float | None = Field(None, gt=0.0)
    explanation: str


class ResponsibleUseNotice(_RUModel):
    result_kind: ResultKind
    audience: Audience = Audience.STUDENT
    headline: str = Field(..., description="One-sentence statement of what the result is")
    what_this_measures: str
    what_this_does_not_measure: list[str] = Field(default_factory=list)
    key_factors: list[FactorExplanation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    information_sufficiency: InformationSufficiency = InformationSufficiency.SUFFICIENT
    missing_information: list[str] = Field(default_factory=list)
    show_score_as_assessment: bool = Field(
        True,
        description=(
            "False when information is insufficient: the UI should show 'not enough information "
            "to assess' instead of presenting the number as a judgement."
        ),
    )
    human_review_recommended: bool = False
    human_review_reasons: list[str] = Field(default_factory=list)
    decision_support_only: bool = Field(
        True,
        description="Always True: the result must not be the sole basis of a placement decision.",
    )
    usage_guidance: str
    guidance_version: str = RESPONSIBLE_USE_VERSION


__all__ = [
    "RESPONSIBLE_USE_VERSION",
    "Audience",
    "FactorEffect",
    "FactorExplanation",
    "InformationSufficiency",
    "ResponsibleUseNotice",
    "ResultKind",
]

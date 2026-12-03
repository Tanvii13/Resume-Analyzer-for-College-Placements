"""
Sprint 6 Module C: Responsible Use of Automated Results (US-18).

Builds a `ResponsibleUseNotice` for:

- a resume analysis (`Sprint3AnalysisResult`)          -> `for_resume_analysis`
- a resume-job comparison (`JobMatchResult` + gap)     -> `for_job_match`
- an opportunity ranking (`OpportunityRankingReport`)   -> `for_opportunity_ranking`

Rules are deterministic and read only results that already exist; nothing is re-scored, and
no score value is changed. `find_prohibited_claims` is a wording audit used by the pipelines
and tests to make sure no generated text presents a score as ability or as a hiring
probability.

No HTTP, database or LLM dependencies.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from app.nlp.responsible_use.schemas import (
    Audience,
    FactorEffect,
    FactorExplanation,
    InformationSufficiency,
    ResponsibleUseNotice,
    ResultKind,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.nlp.analysis.schemas import Sprint3AnalysisResult
    from app.nlp.job_matching.matcher_schemas import JobMatchResult
    from app.nlp.job_matching.ranking_schemas import OpportunityRankingReport
    from app.nlp.job_matching.schemas import ParsedJobDescription
    from app.nlp.job_matching.skill_gap_schemas import SkillGapReport
    from app.nlp.schemas import CandidateProfile

# ---------------------------------------------------------------- thresholds
LOW_EXTRACTION_CONFIDENCE = 0.6
VERY_LOW_EXTRACTION_CONFIDENCE = 0.4
MIN_EVIDENCE_UNITS = 3            # skills + education + projects + experience entries
LOW_MATCH_CONFIDENCE = 0.6
UNCERTAIN_REQUIREMENT_SHARE = 0.5
MIN_JOB_REQUIREMENTS = 3          # below this (and no skills), a match score is not meaningful
BOUNDARY_MARGIN = 3.0             # points either side of a label / tier boundary
RESUME_LABEL_BOUNDARIES = (50.0, 70.0, 85.0)
FIT_TIER_BOUNDARIES = (50.0, 70.0)

# ---------------------------------------------------------------- fixed text
RESUME_NOT_MEASURED = [
    "The student's ability, intelligence, skill level or potential.",
    "The probability of being shortlisted, selected or hired by any employer.",
    "Fit for a particular job; job-match results are calculated separately.",
    "Anything that is not written in the resume text.",
]
JOB_NOT_MEASURED = [
    "The probability of being shortlisted, interviewed, selected or hired.",
    "The student's ability or how well they would perform in the role.",
    "Requirements the job description does not state, or recruiter preferences.",
    "Skills the student has but has not written in the resume.",
]
GENERAL_LIMITATIONS = [
    "The result is produced by fixed, rule-based text analysis; it does not understand context the way a person does.",
    "Different wording for the same experience can change the result slightly.",
    ("Information that was not extracted correctly from the file (for example scanned images, "
     "tables or multi-column layouts) is treated as missing."),
]

# Wording that would present a score as an ability measure or a hiring probability.
_PROHIBITED_PATTERNS: tuple[tuple[str, re.Pattern], ...] = tuple(
    (label, re.compile(pattern, re.IGNORECASE))
    for label, pattern in (
        ("hiring probability", (r"\b(probability|likelihood|odds|chances?)\s+(of|to|for)\s+(being\s+|getting\s+)?"
                                r"(hired|selected|shortlisted|placed|an?\s+offer|recruited|interviewed)")),
        ("percent chance", r"\d+(\.\d+)?\s*%\s*(chance|likely|probability)"),
        ("outcome promise", r"\b(will|guaranteed\s+to)\s+(be|get)\s+(hired|selected|shortlisted|placed)"),
        ("guarantee", r"\bguarantee(s|d)?\s+(a\s+)?(job|placement|offer|selection|interview)"),
        ("ability claim", (r"\b(score|rating|result)\s+(shows|measures|reflects|proves)\s+(your|the\s+student'?s?|their)\s+"
                           r"(ability|intelligence|talent|potential|competence)")),
        ("ability label", r"\b(talented|untalented|incompetent|unemployable|low[- ]ability|high[- ]ability)\b"),
        ("employability score", r"\bemployability\s+(score|rating|index)"),
    )
)


_NEGATION = re.compile(r"\b(not|no|never|nor|without|cannot|doesn't|does\s+not|isn't|is\s+not)\b[^.;]{0,40}$",
                       re.IGNORECASE)


def find_prohibited_claims(texts: Iterable[str | None]) -> list[str]:
    """Return '<label>: <text>' for every text that presents a score irresponsibly.

    A phrase that is explicitly negated ("this is not a probability of being hired") is a
    responsible disclaimer, not a claim, and is ignored.
    """
    found: list[str] = []
    for text in texts:
        if not text:
            continue
        for label, pattern in _PROHIBITED_PATTERNS:
            for m in pattern.finditer(text):
                if _NEGATION.search(text[: m.start()]):
                    continue
                found.append(f"{label}: {text[:120]}")
                break
    return found


def analysis_texts(analysis: Sprint3AnalysisResult) -> list[str]:
    """Every user-facing sentence produced by a resume analysis."""
    out: list[str] = [analysis.explanations.score_summary, analysis.explanations.job_alignment_note]
    out.extend(analysis.strengths)
    for c in analysis.explanations.score_breakdown:
        out.extend([c.reason, c.what_is_measured, *c.evidence, *c.how_to_improve])
        out.extend(d.reason for d in c.deductions)
    for i in analysis.explanations.improvement_areas:
        out.extend([i.title, i.what_was_detected, i.why_it_matters])
    for r in analysis.explanations.recommendations:
        out.extend([r.title, r.reason, r.suggested_action, r.why_this_priority])
    if analysis.responsible_use is not None:
        out.extend(notice_texts(analysis.responsible_use))
    return [t for t in out if t]


def notice_texts(notice: ResponsibleUseNotice) -> list[str]:
    out = [notice.headline, notice.usage_guidance, *notice.limitations, *notice.human_review_reasons,
           *notice.missing_information]
    out.extend(f.explanation for f in notice.key_factors)
    return out


def _near_boundary(score: float | None, boundaries: Sequence[float]) -> float | None:
    if score is None:
        return None
    for b in boundaries:
        if abs(score - b) < BOUNDARY_MARGIN:
            return b
    return None


def _value(x) -> str:
    return getattr(x, "value", x) if x is not None else ""


class ResponsibleUseBuilder:
    """Builds responsible-use notices from existing NLP results."""

    # ------------------------------------------------------------ resume score
    def for_resume_analysis(
        self,
        analysis: Sprint3AnalysisResult,
        profile: CandidateProfile | None = None,
        audience: Audience = Audience.STUDENT,
    ) -> ResponsibleUseNotice:
        from app.nlp.analysis.explainability import COMPONENT_INFO

        meta = analysis.analysis_metadata
        missing: list[str] = []
        limited: list[str] = []
        insufficient: list[str] = []
        limitations = list(GENERAL_LIMITATIONS)

        if analysis.overall_score is None:
            insufficient.append("The scoring step did not complete, so no score is available.")
        failed = sorted(m for m, s in meta.module_status.items() if s == "failed")
        if failed:
            limited.append(f"Part of the analysis did not complete ({', '.join(failed)}).")
            limitations.append("Some analysis steps failed; the result is based on the steps that completed.")
        if not meta.raw_text_available:
            limited.append("Formatting could not be checked because the resume text was not supplied.")
            limitations.append("Formatting was not analysed; that part of the score uses a neutral default.")

        conf = meta.extraction_confidence
        if conf is not None and conf < VERY_LOW_EXTRACTION_CONFIDENCE:
            insufficient.append(f"The resume text could not be read reliably (extraction confidence {conf:.2f}).")
        elif conf is not None and conf < LOW_EXTRACTION_CONFIDENCE:
            limited.append(f"Parts of the resume may not have been read correctly (extraction confidence {conf:.2f}).")

        if profile is not None:
            skills = len(profile.technical_skills)
            units = (min(skills, 3) + len(profile.education) + len(profile.projects)
                     + len(profile.experience) + len(profile.internships))
            if not profile.education:
                missing.append("Education details")
            if not skills:
                missing.append("Technical skills")
            if not profile.projects and not profile.experience and not profile.internships:
                missing.append("Projects, internships or work experience")
            if units < MIN_EVIDENCE_UNITS:
                insufficient.append("Too little resume content was found to assess it meaningfully.")
            elif missing:
                limited.append("Some core resume sections were not found: " + ", ".join(missing) + ".")
            if not (profile.contact.full_name or "").strip():
                limitations.append("No name was detected; this does not affect the score.")

        sufficiency = (InformationSufficiency.INSUFFICIENT if insufficient
                       else InformationSufficiency.LIMITED if limited
                       else InformationSufficiency.SUFFICIENT)

        # --- explanation: which factors raised / lowered the score
        factors: list[FactorExplanation] = []
        comps = sorted(analysis.component_scores.items(),
                       key=lambda kv: (kv[1].score / kv[1].max_score if kv[1].max_score else 0.0, kv[0]))
        for name, comp in comps[:2]:
            if comp.max_score - comp.score < 0.05:
                continue
            label = COMPONENT_INFO.get(name, (name, ""))[0]
            factors.append(FactorExplanation(
                factor=label, effect=FactorEffect.LOWERED, score=round(comp.score, 2), max_score=comp.max_score,
                explanation=comp.reason or f"{label} earned {comp.score:.1f} of {comp.max_score:g} points.",
            ))
        for name, comp in reversed(comps[-2:]):
            if any(f.factor == COMPONENT_INFO.get(name, (name, ""))[0] for f in factors):
                continue
            label = COMPONENT_INFO.get(name, (name, ""))[0]
            factors.append(FactorExplanation(
                factor=label, effect=FactorEffect.RAISED, score=round(comp.score, 2), max_score=comp.max_score,
                explanation=comp.reason or f"{label} earned {comp.score:.1f} of {comp.max_score:g} points.",
            ))

        # --- human review
        reasons: list[str] = [*insufficient, *limited]
        boundary = _near_boundary(analysis.overall_score, RESUME_LABEL_BOUNDARIES)
        if boundary is not None:
            reasons.append(f"The score is within {BOUNDARY_MARGIN:g} points of the {boundary:g} label boundary, "
                           "so a small wording change could change the label.")
        if audience == Audience.STAFF:
            reasons.append("Staff should read the resume itself before using this score in any decision about a student.")

        if analysis.overall_score is None:
            headline = "No resume score is available for this analysis."
        elif sufficiency == InformationSufficiency.INSUFFICIENT:
            headline = ("There is not enough information in the resume to give a meaningful score; "
                        "the number shown reflects missing content, not the student.")
        else:
            headline = (f"This is a resume document quality score ({analysis.overall_score:.1f}/100), "
                        "not a measure of the student.")

        guidance = (
            "Use this score to decide what to improve in the resume. It is decision support only: it must not be "
            "used on its own to rank, shortlist or reject a student, and any decision should involve a placement "
            "officer who has read the resume."
        )
        if audience == Audience.STUDENT:
            guidance = (
                "Use this score to see what to improve in your resume. It describes the document, not you, and it "
                "does not predict whether you will be selected. A placement officer can review it with you."
            )

        return ResponsibleUseNotice(
            result_kind=ResultKind.RESUME_SCORE,
            audience=audience,
            headline=headline,
            what_this_measures=(
                "How completely and clearly the resume document presents education, skills, projects and "
                "experience, judged by fixed scoring rules"
                + (f" (rule version {analysis.rule_version})." if analysis.rule_version else ".")
            ),
            what_this_does_not_measure=list(RESUME_NOT_MEASURED),
            key_factors=factors,
            limitations=limitations,
            information_sufficiency=sufficiency,
            missing_information=missing,
            show_score_as_assessment=(sufficiency != InformationSufficiency.INSUFFICIENT
                                      and analysis.overall_score is not None),
            human_review_recommended=bool(reasons),
            human_review_reasons=reasons,
            usage_guidance=guidance,
        )

    # --------------------------------------------------------------- job match
    def for_job_match(
        self,
        match: JobMatchResult | None,
        job: ParsedJobDescription | None = None,
        skill_gap: SkillGapReport | None = None,
        relevance_score: float | None = None,
        audience: Audience = Audience.STUDENT,
    ) -> ResponsibleUseNotice:
        missing: list[str] = []
        limited: list[str] = []
        insufficient: list[str] = []
        limitations = list(GENERAL_LIMITATIONS)
        factors: list[FactorExplanation] = []

        if match is None:
            insufficient.append("The resume and job description could not be compared.")
        else:
            total = len(match.all_matches)
            if total == 0:
                insufficient.append("No requirements could be read from the job description.")
            if job is not None and not job.required_technical_skills and not job.preferred_technical_skills:
                missing.append("Technical skill requirements in the job description")
                (insufficient if total < MIN_JOB_REQUIREMENTS else limited).append(
                    "The job description lists no technical skills, so the match is based on general requirements only.")
            uncertain = len(match.uncertain_requirements)
            if total and uncertain / total >= UNCERTAIN_REQUIREMENT_SHARE:
                limited.append(f"{uncertain} of {total} requirements were too vague to evaluate.")
            if match.confidence < LOW_MATCH_CONFIDENCE:
                limited.append(f"The comparison has low confidence ({match.confidence:.2f}).")

            comps = sorted(match.component_scores.values(), key=lambda c: (c.percentage, c.category))
            for c in [c for c in comps if c.total_count or c.percentage < 100][:2]:
                if c.percentage >= 100:
                    continue
                factors.append(FactorExplanation(
                    factor=c.category.replace("_", " ").capitalize(), effect=FactorEffect.LOWERED,
                    score=round(c.earned_score, 2), max_score=c.max_score, explanation=c.explanation,
                ))
            for c in reversed(comps[-2:]):
                name = c.category.replace("_", " ").capitalize()
                if c.percentage <= 0 or any(f.factor == name for f in factors):
                    continue
                factors.append(FactorExplanation(
                    factor=name, effect=FactorEffect.RAISED, score=round(c.earned_score, 2),
                    max_score=c.max_score, explanation=c.explanation,
                ))

        if skill_gap is not None:
            status = _value(skill_gap.eligibility_status)
            if status == "unknown":
                limitations.append("Eligibility rules (branch, CPI, batch) could not be fully checked from the resume.")
            elif status == "not_met":
                limited.append("The resume may not meet a stated eligibility rule; this should be confirmed "
                               "against official records, which can differ from what the resume shows.")

        score = relevance_score if relevance_score is not None else (match.overall_score if match else None)
        sufficiency = (InformationSufficiency.INSUFFICIENT if insufficient
                       else InformationSufficiency.LIMITED if limited
                       else InformationSufficiency.SUFFICIENT)
        reasons = [*insufficient, *limited]
        boundary = _near_boundary(score, FIT_TIER_BOUNDARIES)
        if boundary is not None:
            reasons.append(f"The match score is within {BOUNDARY_MARGIN:g} points of the {boundary:g} fit-tier boundary.")
        if audience == Audience.STAFF:
            reasons.append("Staff should not shortlist or exclude a student on this score alone.")

        if sufficiency == InformationSufficiency.INSUFFICIENT or score is None:
            headline = "There is not enough information to compare this resume with this job."
        else:
            headline = (f"This shows how many of the job's stated requirements appear in the resume ({score:.0f}/100); "
                        "it is not a probability of being selected.")

        return ResponsibleUseNotice(
            result_kind=ResultKind.JOB_MATCH,
            audience=audience,
            headline=headline,
            what_this_measures=(
                "How many of the job description's stated requirements (skills, experience, projects, education) "
                "are shown in the resume, weighted by requirement type."
            ),
            what_this_does_not_measure=list(JOB_NOT_MEASURED),
            key_factors=factors,
            limitations=limitations,
            information_sufficiency=sufficiency,
            missing_information=missing,
            show_score_as_assessment=(sufficiency != InformationSufficiency.INSUFFICIENT and score is not None),
            human_review_recommended=bool(reasons),
            human_review_reasons=reasons,
            usage_guidance=(
                "Use the matched and missing requirements to decide whether to apply and what to learn or add to "
                "the resume. Recruiters make their own decisions; this score does not predict them."
                if audience == Audience.STUDENT else
                "Use the requirement evidence as a starting point for review. The score is decision support only "
                "and must not be used as an automatic shortlist or rejection."
            ),
        )

    # ------------------------------------------------------ opportunity ranking
    def for_opportunity_ranking(
        self, report: OpportunityRankingReport, audience: Audience = Audience.STUDENT
    ) -> ResponsibleUseNotice:
        limited: list[str] = []
        insufficient: list[str] = []
        if report.total_evaluated == 0:
            insufficient.append("No opportunities were evaluated.")
        if report.errors:
            limited.append(f"{len(report.errors)} opportunities could not be evaluated.")
        sufficiency = (InformationSufficiency.INSUFFICIENT if insufficient
                       else InformationSufficiency.LIMITED if limited
                       else InformationSufficiency.SUFFICIENT)
        reasons = [*insufficient, *limited]
        if audience == Audience.STAFF:
            reasons.append("Staff should not use this ordering to decide which students may apply.")
        return ResponsibleUseNotice(
            result_kind=ResultKind.OPPORTUNITY_RANKING,
            audience=audience,
            headline="Openings are ordered by how many of their stated requirements appear in the resume.",
            what_this_measures="Relative requirement coverage of each opening by this resume.",
            what_this_does_not_measure=list(JOB_NOT_MEASURED),
            limitations=list(GENERAL_LIMITATIONS),
            information_sufficiency=sufficiency,
            show_score_as_assessment=sufficiency != InformationSufficiency.INSUFFICIENT,
            human_review_recommended=bool(reasons),
            human_review_reasons=reasons,
            usage_guidance=(
                "Treat the order as a suggestion of where your resume already lines up; you may still apply to any "
                "opening you are eligible for."
                if audience == Audience.STUDENT else
                "The order is decision support only and must not restrict which openings a student can apply to."
            ),
        )


_default = ResponsibleUseBuilder()


def build_resume_notice(analysis, profile=None, audience: Audience = Audience.STUDENT) -> ResponsibleUseNotice:
    return _default.for_resume_analysis(analysis, profile=profile, audience=audience)


def build_job_match_notice(match, job=None, skill_gap=None, relevance_score=None,
                           audience: Audience = Audience.STUDENT) -> ResponsibleUseNotice:
    return _default.for_job_match(match, job=job, skill_gap=skill_gap, relevance_score=relevance_score,
                                  audience=audience)


__all__ = [
    "GENERAL_LIMITATIONS",
    "JOB_NOT_MEASURED",
    "RESUME_NOT_MEASURED",
    "ResponsibleUseBuilder",
    "analysis_texts",
    "build_job_match_notice",
    "build_resume_notice",
    "find_prohibited_claims",
    "notice_texts",
]

"""
Sprint 6 Module C: Responsible Use of Automated Results (US-18).

- resume scores are presented as document quality, never as student ability
- job-match scores are presented as requirement coverage, never as hiring probability
- every result carries an explanation of the factors behind it
- limitations are stated and human review is recommended where needed
- insufficient information is detected and flagged instead of being shown as a judgement
"""

from pathlib import Path

import pytest

from app.nlp.analysis import ResumeAnalysisPipeline
from app.nlp.job_matching import JobMatchingWorkflow
from app.nlp.pipeline import ResumeNLPPipeline
from app.nlp.placement_reports import build_placement_report
from app.nlp.responsible_use import (
    Audience,
    InformationSufficiency,
    ResponsibleUseBuilder,
    ResponsibleUseNotice,
    ResultKind,
    analysis_texts,
    find_prohibited_claims,
    notice_texts,
)
from app.nlp.staff_insights import build_staff_analysis

FIXTURES = Path(__file__).parent / "fixtures"
RESUMES = {p.stem: p.read_text(encoding="utf-8") for p in sorted((FIXTURES / "resumes").glob("*.txt"))}
JOBS = {p.stem: p.read_text(encoding="utf-8") for p in sorted((FIXTURES / "sprint4" / "jobs").glob("*.txt"))}


@pytest.fixture(scope="module")
def analyses():
    pipeline = ResumeAnalysisPipeline()
    return {k: pipeline.analyze_text(t, "resume.txt") for k, t in RESUMES.items()}


@pytest.fixture(scope="module")
def fits():
    wf = JobMatchingWorkflow()
    resume = RESUMES["01_daiict_standard"]
    return {k: wf.compare(resume, jd, job_id=k) for k, jd in JOBS.items()}


# ------------------------------------------------------------- resume score
@pytest.mark.parametrize("case", sorted(RESUMES))
def test_every_analysis_has_a_notice(analyses, case):
    notice = analyses[case].responsible_use
    assert isinstance(notice, ResponsibleUseNotice)
    assert notice.result_kind == ResultKind.RESUME_SCORE
    assert notice.decision_support_only is True


@pytest.mark.parametrize("case", sorted(RESUMES))
def test_resume_score_is_not_presented_as_ability(analyses, case):
    notice = analyses[case].responsible_use
    not_measured = " ".join(notice.what_this_does_not_measure).lower()
    assert "ability" in not_measured and "hired" in not_measured
    assert "resume" in notice.what_this_measures.lower()
    assert "not" in notice.headline.lower()


@pytest.mark.parametrize("case", sorted(RESUMES))
def test_no_generated_text_claims_ability_or_hiring_probability(analyses, case):
    result = analyses[case]
    assert find_prohibited_claims(analysis_texts(result)) == []
    assert result.analysis_metadata.consistency_checks["no_ability_or_hiring_probability_claims"] is True


@pytest.mark.parametrize("case", sorted(RESUMES))
def test_resume_notice_explains_score_factors(analyses, case):
    result = analyses[case]
    notice = result.responsible_use
    if result.overall_score is None:
        return
    assert notice.key_factors, case
    labels = {f.factor for f in notice.key_factors}
    assert labels  # factors are named score components
    for f in notice.key_factors:
        assert f.explanation.strip()
        assert f.score is not None and f.max_score is not None and f.score <= f.max_score + 1e-9


def test_limitations_always_present(analyses):
    for result in analyses.values():
        assert len(result.responsible_use.limitations) >= 3


def test_sparse_resume_is_flagged_insufficient(analyses):
    notice = analyses["06_minimal_sparse"].responsible_use
    assert notice.information_sufficiency == InformationSufficiency.INSUFFICIENT
    assert notice.show_score_as_assessment is False
    assert notice.human_review_recommended is True
    assert notice.missing_information
    assert "not enough information" in notice.headline.lower()


def test_complete_resume_is_sufficient(analyses):
    notice = analyses["03_skills_first_order"].responsible_use
    assert notice.information_sufficiency == InformationSufficiency.SUFFICIENT
    assert notice.show_score_as_assessment is True


def test_missing_raw_text_limits_the_result():
    profile = ResumeNLPPipeline().process(RESUMES["01_daiict_standard"], "resume.txt")
    result = ResumeAnalysisPipeline().analyze(profile, raw_text=None)
    notice = result.responsible_use
    assert notice.information_sufficiency == InformationSufficiency.LIMITED
    assert any("Formatting" in r for r in notice.human_review_reasons)


def test_empty_resume_is_insufficient_and_never_judged():
    result = ResumeAnalysisPipeline().analyze_text("", "empty.txt")
    notice = result.responsible_use
    assert notice.information_sufficiency == InformationSufficiency.INSUFFICIENT
    assert notice.show_score_as_assessment is False


def test_scoring_failure_produces_insufficient_notice(monkeypatch):
    pipeline = ResumeAnalysisPipeline()
    monkeypatch.setattr(pipeline.scoring_engine, "evaluate", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    result = pipeline.analyze_text(RESUMES["01_daiict_standard"], "resume.txt")
    assert result.overall_score is None
    assert result.responsible_use.information_sufficiency == InformationSufficiency.INSUFFICIENT
    assert result.responsible_use.headline.startswith("No resume score")


def test_score_near_label_boundary_recommends_review(analyses):
    flagged = [r for r in analyses.values()
               if r.overall_score is not None and any(abs(r.overall_score - b) < 3 for b in (50, 70, 85))]
    assert flagged, "fixture set should contain a boundary case"
    for r in flagged:
        assert any("boundary" in x for x in r.responsible_use.human_review_reasons)


def test_notice_failure_never_breaks_analysis(monkeypatch):
    pipeline = ResumeAnalysisPipeline()
    monkeypatch.setattr(pipeline.responsible_use_builder, "for_resume_analysis",
                        lambda *a, **k: (_ for _ in ()).throw(ValueError("boom")))
    result = pipeline.analyze_text(RESUMES["01_daiict_standard"], "resume.txt")
    assert result.overall_score is not None
    assert result.responsible_use is None
    assert any(e.module == "responsible_use" for e in result.analysis_metadata.errors)
    assert all("boom" not in e.message for e in result.analysis_metadata.errors)


# --------------------------------------------------------------- job match
@pytest.mark.parametrize("job", sorted(JOBS))
def test_job_match_is_not_presented_as_hiring_probability(fits, job):
    fit = fits[job]
    notice = fit.responsible_use
    assert notice is not None and notice.result_kind == ResultKind.JOB_MATCH
    assert any("probability" in x.lower() for x in notice.what_this_does_not_measure)
    texts = notice_texts(notice) + [fit.summary] + fit.match.scoring_explanations
    assert find_prohibited_claims(texts) == []
    assert any("not a probability" in e for e in fit.match.scoring_explanations)


@pytest.mark.parametrize("job", sorted(JOBS))
def test_job_match_explains_factors(fits, job):
    assert fits[job].responsible_use.key_factors


def test_vague_job_description_is_insufficient():
    fit = JobMatchingWorkflow().compare(RESUMES["01_daiict_standard"], "Good team player wanted.")
    notice = fit.responsible_use
    assert notice.information_sufficiency == InformationSufficiency.INSUFFICIENT
    assert notice.show_score_as_assessment is False
    assert notice.human_review_recommended


def test_eligibility_doubt_recommends_confirming_records(fits):
    # Fixture resume graduates in 2025; j01 is for the 2026/2027 batches.
    notice = fits["j01_backend_intern"].responsible_use
    assert any("official records" in r for r in notice.human_review_reasons)


def test_workflow_stage_status_shape_unchanged(fits):
    assert set(fits["j01_backend_intern"].metadata.stage_status) == {
        "resume", "job_description", "matching", "skill_gap", "relevance"}


def test_ranking_report_has_notice():
    report = JobMatchingWorkflow().rank(RESUMES["01_daiict_standard"], list(JOBS.values())[:3])
    assert report.responsible_use is not None
    assert report.responsible_use.result_kind == ResultKind.OPPORTUNITY_RANKING
    # backend adapter shape is unchanged
    assert set(report.to_backend_response()) == {
        "total_opportunities_evaluated", "matched_opportunities_count", "has_suitable_matches",
        "guidance_message", "recommended_opportunities"}


# --------------------------------------------------------------- staff view
def test_staff_notice_requires_human_decision(analyses):
    profile = ResumeNLPPipeline().process(RESUMES["01_daiict_standard"], "resume.txt")
    staff = build_staff_analysis(profile, analyses["01_daiict_standard"])
    notice = staff.responsible_use
    assert notice.audience == Audience.STAFF
    assert notice.human_review_recommended
    assert "must not be used on its own" in notice.usage_guidance
    dumped = staff.model_dump_json()
    for secret in ("Aarav", "aarav.sharma", "98250"):
        assert secret not in dumped


def test_placement_report_states_scores_are_not_ability():
    report = build_placement_report([])
    assert any("not students' ability" in x for x in report.limitations)


# ---------------------------------------------------------- wording audit
@pytest.mark.parametrize("text", [
    "Your score shows your ability as an engineer.",
    "You have a 78% chance of being hired.",
    "Probability of being selected: high",
    "You will be shortlisted by this company.",
    "This guarantees a placement offer.",
    "Employability score: 82",
])
def test_audit_flags_irresponsible_wording(text):
    assert find_prohibited_claims([text])


@pytest.mark.parametrize("text", [
    "This is not a probability of being hired.",
    "It does not predict whether you will be selected.",
    "Add measurable results to your project bullets.",
])
def test_audit_allows_disclaimers_and_advice(text):
    assert find_prohibited_claims([text]) == []


def test_builder_is_deterministic(analyses):
    builder = ResponsibleUseBuilder()
    r = analyses["02_fresher_no_experience"]
    assert builder.for_resume_analysis(r) == builder.for_resume_analysis(r)

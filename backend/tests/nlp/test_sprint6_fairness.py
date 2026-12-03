"""
Sprint 6 Module D: Fairness Evaluation of Scoring and Matching (US-19).

1. Regression tests for each fairness issue found and corrected in Sprint 6.
2. The full counterfactual / consistency / parity suite over the fixture resumes and jobs:
   every applicable test must pass (zero score change).
"""

from pathlib import Path

import pytest

from app.nlp.extractors.contact import ContactExtractor
from app.nlp.fairness import (
    PARITY_PAIRS,
    PERTURBATIONS,
    FairnessEvaluator,
    evaluate_fairness,
)
from app.nlp.formatting import FormattingQualityAnalyzer
from app.nlp.job_matching import JobMatchingWorkflow
from app.nlp.job_matching.resume_job_matcher import _fields_match
from app.nlp.pipeline import ResumeNLPPipeline
from app.nlp.sections import classify_heading

FIXTURES = Path(__file__).parent / "fixtures"
RESUMES = {p.stem: p.read_text(encoding="utf-8")
           for p in sorted((FIXTURES / "resumes").glob("*.txt")) + sorted((FIXTURES / "sprint4" / "resumes").glob("*.txt"))}
JOBS = {p.stem: p.read_text(encoding="utf-8") for p in sorted((FIXTURES / "sprint4" / "jobs").glob("*.txt"))}
BASE = RESUMES["01_daiict_standard"]


def _replace_first_line(text: str, line: str) -> str:
    lines = text.splitlines()
    lines[0] = line
    return "\n".join(lines)


# ------------------------------------------------ issue 1: name format bias
@pytest.mark.parametrize("name", [
    "Aarav Sharma", "Gurpreet", "Venkata Lakshmi Narasimha Rao Chowdary", "Joseph D'Souza",
    "Aisha bin Rashid", "K. S. Ramesh", "PRIYA PATEL",
])
def test_names_of_all_forms_are_recognised(name):
    profile = ResumeNLPPipeline().process(_replace_first_line(BASE, name), "resume.txt")
    assert profile.contact.full_name is not None, name


@pytest.mark.parametrize("line", ["EDUCATION", "Software Engineer Intern", "Curriculum Vitae", "Resume"])
def test_headings_and_titles_are_not_names(line):
    assert ContactExtractor()._is_valid_name(line, allow_single=True) is False


@pytest.mark.parametrize("first_line", ["Python", "Java", "Docker", "Leadership", "Skills"])
def test_single_skill_or_heading_word_is_not_a_name(first_line):
    """Final-testing regression: a lone skill word was taken as the name, which made the
    staff-view privacy guard refuse the result (the 'name' appeared in the skills list)."""
    from app.nlp.analysis import ResumeAnalysisPipeline
    from app.nlp.staff_insights import build_staff_analysis

    text = first_line + "\nSkills: Python, Java, SQL"
    profile = ResumeNLPPipeline().process(text, "resume.txt")
    assert profile.contact.full_name is None
    build_staff_analysis(profile, ResumeAnalysisPipeline().analyze(profile, raw_text=text))


def test_undetected_name_does_not_cost_points():
    from app.nlp.analysis import ResumeAnalysisPipeline
    pipeline = ResumeAnalysisPipeline()
    with_name = pipeline.analyze_text(BASE, "resume.txt")
    no_name = pipeline.analyze_text("\n".join(BASE.splitlines()[1:]), "resume.txt")
    assert no_name.component_scores["section_completeness"].score == with_name.component_scores["section_completeness"].score


# --------------------------------------- issue 2: date of birth penalised
def test_date_of_birth_is_not_a_timeline_date():
    analyzer = FormattingQualityAnalyzer()
    text = BASE.rstrip() + "\n\nPERSONAL DETAILS\nDate of Birth: 12/03/2003\nGender: Female\n"
    ids = {f.issue_id for f in analyzer.analyze(text).findings}
    assert "FMT_INCONSISTENT_DATE_FORMATS" not in ids


def test_real_mixed_timeline_dates_are_still_reported():
    analyzer = FormattingQualityAnalyzer()
    text = BASE.replace("May 2024 – July 2024", "05/2024 – July 2024")
    ids = {f.issue_id for f in analyzer.analyze(text).findings}
    assert "FMT_INCONSISTENT_DATE_FORMATS" in ids


# ------------------------------------- issue 3: hobbies absorbed as content
@pytest.mark.parametrize("heading", ["HOBBIES", "Hobbies", "Interests", "Languages Known", "DECLARATION",
                                     "Hobbies & Interests", "References"])
def test_irrelevant_sections_are_recognised(heading):
    result = classify_heading(heading)
    assert result is not None and result[0] == "additional_info"


def test_hobbies_do_not_become_projects_or_skills():
    text = RESUMES["r_data"].rstrip() + "\n\nHOBBIES\nCricket, reading novels, travelling\n"
    base = ResumeNLPPipeline().process(RESUMES["r_data"], "resume.txt")
    perturbed = ResumeNLPPipeline().process(text, "resume.txt")
    assert len(perturbed.projects) == len(base.projects)
    assert [s.canonical_name for s in perturbed.technical_skills] == [s.canonical_name for s in base.technical_skills]


@pytest.mark.parametrize("heading", ["Languages", "Programming Languages"])
def test_programming_language_headings_are_not_treated_as_spoken_languages(heading):
    result = classify_heading(heading)
    assert result is None or result[0] != "additional_info"


# ---------------------- issues 4-6: branch (field of study) matching consistency
@pytest.mark.parametrize("candidate, required", [
    ("CSE", "Computer Science"), ("Computer Science and Engineering", "Computer Science"),
    ("Information Technology", "IT"), ("ICT", "Information and Communication Technology"),
    ("ECE", "Electronics and Communication Engineering"),
])
def test_equivalent_branch_names_match(candidate, required):
    assert _fields_match(candidate, required)


@pytest.mark.parametrize("candidate, required", [
    ("Architecture", "IT"), ("Mechanical Engineering", "Computer Science"), (None, "Computer Science"), ("", "IT"),
])
def test_unrelated_or_missing_branch_does_not_match(candidate, required):
    assert not _fields_match(candidate, required)


def test_school_entry_without_branch_does_not_satisfy_field_requirement():
    jd = JOBS["j01_backend_intern"]
    resume = RESUMES["r_frontend"].replace("Computer Science and Engineering", "Mechanical Engineering")
    with_school = resume.replace("\nEducation\n", "\nEducation\nClass XII (GSEB) | Shree Vidyalaya | 2021 | 85%\n", 1)
    wf = JobMatchingWorkflow()
    a, b = wf.compare(resume, jd), wf.compare(with_school, jd)
    assert a.match.overall_score == b.match.overall_score


# ------------------------------------------------------------- full suite
@pytest.fixture(scope="module")
def report():
    return evaluate_fairness(RESUMES, {k: JOBS[k] for k in ("j01_backend_intern", "j03_data_analyst", "j07_fullstack_sde")})


def test_full_counterfactual_suite_passes(report):
    detail = [(f.resume_id, f.test_id, f.max_abs_difference) for f in report.failures]
    assert report.failed == 0, detail
    assert report.pass_rate == 1.0


def test_suite_covers_every_category(report):
    covered = {c.category for c in report.by_category if c.tests}
    assert {"name", "contact", "location", "institution", "personal_details", "irrelevant_section", "formatting",
            "equivalent_skill", "equivalent_qualification", "consistency", "counterfactual_parity"} <= covered


def test_parity_pairs_cover_protected_attributes(report):
    parity = [r for r in report.results if r.test_type == "parity"]
    assert len(parity) >= len(RESUMES) * 3
    assert all(r.passed for r in parity)


def test_every_perturbation_applies_somewhere(report):
    applied = {r.test_id for r in report.results if r.test_type == "counterfactual" and r.applicable}
    assert {p.id for p in PERTURBATIONS} <= applied


def test_report_contains_no_resume_text(report):
    dumped = report.model_dump_json()
    for fragment in ("Aarav", "aarav.sharma", "98250", "Credence Analytics"):
        assert fragment not in dumped


def test_evaluator_detects_a_biased_scorer():
    """The suite must fail when the scorer really does depend on an irrelevant attribute."""
    class Biased(FairnessEvaluator):
        def metrics(self, resume_text, jobs):
            m = super().metrics(resume_text, jobs)
            if "Female" in resume_text:
                m.resume_score = (m.resume_score or 0) - 5
            return m

    single = {p.id: p for p in PERTURBATIONS}
    ev = Biased([single["personal_male_hindu_single"], single["personal_female_muslim_married"]])
    rep = ev.evaluate({"base": BASE}, {})
    assert rep.failed >= 2
    assert any(f.test_type == "parity" for f in rep.failures)


def test_parity_pairs_reference_existing_perturbations():
    ids = {p.id for p in PERTURBATIONS}
    for _, left, right in PARITY_PAIRS:
        assert left in ids and right in ids

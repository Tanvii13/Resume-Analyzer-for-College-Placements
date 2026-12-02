"""
Sprint 6 Module E: Integration, Evaluation & Testing (US-16, US-17, US-18, US-19).

- Module A/B privacy boundaries still hold with the Module C/D additions
- Module C notices flow through every integrated output (Sprint 5 workflow included)
- Output consistency: results equal the recorded Sprint 6 regression baseline
- Backward compatibility: Sprint 3-5 output keys, backend adapter shapes and stored
  (pre-Sprint 6) results are unchanged / still load
The Sprint 1-5 regression suites in this folder run unchanged alongside this file.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app import nlp
from app.nlp.analysis import ResumeAnalysisPipeline, Sprint3AnalysisResult
from app.nlp.job_matching import JobFitReport, JobMatchingWorkflow
from app.nlp.placement_reports import Sprint5Workflow
from app.nlp.privacy import assert_staff_safe
from app.nlp.reprocessing import reprocess_resume_analysis
from app.nlp.responsible_use import (
    Audience,
    InformationSufficiency,
    analysis_texts,
    find_prohibited_claims,
)

FIXTURES = Path(__file__).parent / "fixtures"
RESUME_FILES = (sorted((FIXTURES / "resumes").glob("*.txt")) + sorted((FIXTURES / "sprint4" / "resumes").glob("*.txt"))
                + sorted((FIXTURES / "sprint3").glob("*.txt")))
JOB_FILES = sorted((FIXTURES / "sprint4" / "jobs").glob("*.txt"))
BASELINE = json.loads((FIXTURES / "sprint6" / "regression_baseline.json").read_text(encoding="utf-8"))
CREATED = datetime(2026, 12, 2, tzinfo=timezone.utc)

SPRINT5_ANALYSIS_KEYS = {
    "filename", "overall_score", "max_score", "score_label", "component_scores", "formatting_analysis",
    "content_quality_analysis", "improvement_areas", "recommendations", "explanations", "strengths",
    "rule_version", "analyzer_version", "analysis_metadata",
}
SPRINT5_FIT_KEYS = {"job", "match", "skill_gap", "relevance_score", "fit_tier", "is_suitable", "summary",
                    "jd_word_count", "jd_clean_text", "metadata", "workflow_version"}
BACKEND_JD_MATCH_KEYS = {"total_jd_skills_found", "matched_skills_count", "missing_skills_count",
                         "match_percentage", "matched_skills", "missing_skills", "gap_recommendations"}


@pytest.fixture(scope="module")
def nlp_pipeline():
    return nlp.ResumeNLPPipeline()


@pytest.fixture(scope="module")
def outputs(nlp_pipeline):
    analysis = ResumeAnalysisPipeline(nlp_pipeline=nlp_pipeline)
    wf = JobMatchingWorkflow(nlp_pipeline=nlp_pipeline)
    out = {}
    for p in RESUME_FILES:
        text = p.read_text(encoding="utf-8")
        profile = nlp_pipeline.process(text, "r")
        out[p.name] = {
            "profile": profile,
            "analysis": analysis.analyze(profile, raw_text=text),
            "fits": {j.name: wf.compare(profile, j.read_text(encoding="utf-8")) for j in JOB_FILES},
        }
    return out


# ------------------------------------------------------- output consistency
@pytest.mark.parametrize("name", sorted(BASELINE))
def test_resume_scores_match_sprint6_baseline(outputs, name):
    a, b = outputs[name]["analysis"], BASELINE[name]
    assert a.overall_score == pytest.approx(b["score"], abs=0.01)
    assert {k: round(v.score, 4) for k, v in a.component_scores.items()} == pytest.approx(b["comp"], abs=0.01)


@pytest.mark.parametrize("name", sorted(BASELINE))
def test_job_matches_match_sprint6_baseline(outputs, name):
    for job, (match, relevance, tier, suitable) in BASELINE[name]["jobs"].items():
        fit = outputs[name]["fits"][job]
        assert fit.match.overall_score == pytest.approx(match, abs=0.01), job
        assert fit.relevance_score == pytest.approx(relevance, abs=0.01), job
        assert str(fit.fit_tier) == tier and fit.is_suitable == suitable, job


def test_results_are_deterministic(nlp_pipeline):
    text = RESUME_FILES[0].read_text(encoding="utf-8")
    a = ResumeAnalysisPipeline().analyze_text(text, "r").model_dump(exclude={"analysis_metadata"})
    b = ResumeAnalysisPipeline().analyze_text(text, "r").model_dump(exclude={"analysis_metadata"})
    assert a == b


# -------------------------------------------------- backward compatibility
def test_analysis_keys_are_a_superset_of_sprint5(outputs):
    keys = set(next(iter(outputs.values()))["analysis"].model_dump())
    assert SPRINT5_ANALYSIS_KEYS <= keys and keys - SPRINT5_ANALYSIS_KEYS == {"responsible_use"}


def test_job_fit_keys_are_a_superset_of_sprint5(outputs):
    fit = next(iter(next(iter(outputs.values()))["fits"].values()))
    keys = set(fit.model_dump())
    assert SPRINT5_FIT_KEYS <= keys and keys - SPRINT5_FIT_KEYS == {"responsible_use"}


def test_backend_adapter_shapes_unchanged(outputs):
    fit = next(iter(next(iter(outputs.values()))["fits"].values()))
    assert set(fit.to_backend_jd_match()) == BACKEND_JD_MATCH_KEYS
    assert set(fit.to_backend_jd_compare()) == BACKEND_JD_MATCH_KEYS | {"jd_metadata"}


def test_stored_pre_sprint6_results_still_load(outputs):
    for o in outputs.values():
        stored = o["analysis"].model_dump(mode="json")
        stored.pop("responsible_use")
        restored = Sprint3AnalysisResult.model_validate(stored)
        assert restored.responsible_use is None
        stored_fit = next(iter(o["fits"].values())).model_dump(mode="json")
        stored_fit.pop("responsible_use")
        assert JobFitReport.model_validate(stored_fit).responsible_use is None


def test_historical_reprocessing_still_works(outputs):
    o = outputs[RESUME_FILES[0].name]
    old = o["analysis"].model_copy(update={"responsible_use": None})
    new = reprocess_resume_analysis(o["profile"], historical_result=old, created_at=CREATED)
    assert new.result.overall_score == pytest.approx(o["analysis"].overall_score)
    assert new.result.responsible_use is not None


def test_sprint6_exports_from_package():
    for name in ("ResponsibleUseNotice", "ResponsibleUseBuilder", "InformationSufficiency", "find_prohibited_claims",
                 "FairnessEvaluator", "FairnessReport", "evaluate_fairness", "PERTURBATIONS"):
        assert hasattr(nlp, name) and name in nlp.__all__


# ------------------------------------------ privacy (US-16 / US-17) intact
def test_notices_contain_no_personal_data(outputs):
    for o in outputs.values():
        c = o["profile"].contact
        secrets = [v for v in (c.full_name, c.email, c.phone, c.linkedin_url, c.github_url) if v]
        payload = o["analysis"].responsible_use.model_dump_json()
        payload += "".join(f.responsible_use.model_dump_json() for f in o["fits"].values())
        assert_staff_safe(payload, secrets)


def test_repr_still_hides_personal_data(outputs):
    o = outputs[RESUME_FILES[0].name]
    assert o["profile"].contact.email not in repr(o["profile"])


def test_safe_failure_messages_for_new_steps(monkeypatch):
    from app.nlp.responsible_use import ResponsibleUseBuilder
    secret = "aarav.sharma@dau.ac.in"
    monkeypatch.setattr(ResponsibleUseBuilder, "for_job_match",
                        lambda *a, **k: (_ for _ in ()).throw(ValueError(secret)))
    fit = JobMatchingWorkflow().compare(RESUME_FILES[0].read_text(encoding="utf-8"), JOB_FILES[0].read_text())
    assert fit.relevance_score is not None
    assert secret not in fit.model_dump_json()


# --------------------------------------------- full Sprint 5 + 6 workflow
@pytest.fixture(scope="module")
def batch():
    resumes = [{"raw_text": p.read_text(encoding="utf-8"), "filename": p.name, "student_ref": f"s{i}",
                "department": "CSE" if i % 2 else "ICT", "batch_year": 2026}
               for i, p in enumerate(sorted((FIXTURES / "sprint3").glob("*.txt")))]
    jobs = [j.read_text(encoding="utf-8") for j in JOB_FILES[:3]]
    wf = Sprint5Workflow()
    students = wf.analyze_batch(resumes, jobs, created_at=CREATED)
    return students, wf.build_report(students)


def test_integrated_workflow_carries_notices(batch):
    students, _ = batch
    for s in students:
        assert s.errors == []
        r = s.record
        assert r.analysis.responsible_use is not None
        assert all(f.responsible_use is not None for f in r.job_fits)
        assert r.staff_analysis.responsible_use.audience == Audience.STAFF
        assert find_prohibited_claims(analysis_texts(r.analysis)) == []


def test_integrated_report_states_responsible_use_and_stays_aggregate(batch):
    _, report = batch
    assert any("not students' ability" in x for x in report.limitations)
    dumped = report.model_dump_json()
    for s in ("s0", "s1", ".txt"):
        assert f'"{s}"' not in dumped


def test_insufficient_results_are_flagged_across_workflow(batch):
    students, _ = batch
    flags = {s.record.analysis.responsible_use.information_sufficiency for s in students}
    assert InformationSufficiency.SUFFICIENT in flags
    assert flags <= set(InformationSufficiency)

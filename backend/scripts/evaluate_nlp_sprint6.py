"""
Sprint 6 NLP evaluation (Module E).

1. Fairness (Module D, US-19): runs every counterfactual perturbation, the consistency
   (determinism) test and the counterfactual-parity pairs over all fixture resumes against
   all fixture job descriptions, and reports pass rates and the largest score change.
2. Responsible use (Module C, US-18): checks that every resume analysis and job comparison
   carries a responsible-use notice, that no generated sentence presents a score as ability
   or as a hiring probability, and reports how results were classified for information
   sufficiency and human review.

Usage (from backend/):  python scripts/evaluate_nlp_sprint6.py [--json]
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.nlp.analysis import ResumeAnalysisPipeline
from app.nlp.fairness import evaluate_fairness
from app.nlp.job_matching import JobMatchingWorkflow
from app.nlp.pipeline import ResumeNLPPipeline
from app.nlp.responsible_use import (
    analysis_texts,
    find_prohibited_claims,
    notice_texts,
)

FIXTURES = BACKEND / "tests" / "nlp" / "fixtures"


def _load(paths):
    return {p.stem: p.read_text(encoding="utf-8") for p in paths}


def main() -> int:
    started = time.perf_counter()
    fairness_resumes = _load(sorted((FIXTURES / "resumes").glob("*.txt"))
                             + sorted((FIXTURES / "sprint4" / "resumes").glob("*.txt")))
    all_resumes = {**fairness_resumes, **_load(sorted((FIXTURES / "sprint3").glob("*.txt")))}
    jobs = _load(sorted((FIXTURES / "sprint4" / "jobs").glob("*.txt")))

    fairness = evaluate_fairness(fairness_resumes, jobs)

    nlp = ResumeNLPPipeline()
    analysis = ResumeAnalysisPipeline(nlp_pipeline=nlp)
    wf = JobMatchingWorkflow(nlp_pipeline=nlp)
    resume_sufficiency, job_sufficiency = Counter(), Counter()
    resume_review = job_review = missing_notices = violations = comparisons = 0
    for text in all_resumes.values():
        profile = nlp.process(text, "resume.txt")
        result = analysis.analyze(profile, raw_text=text)
        if result.responsible_use is None:
            missing_notices += 1
            continue
        resume_sufficiency[result.responsible_use.information_sufficiency.value] += 1
        resume_review += result.responsible_use.human_review_recommended
        violations += len(find_prohibited_claims(analysis_texts(result)))
        for jd in jobs.values():
            fit = wf.compare(profile, jd)
            comparisons += 1
            if fit.responsible_use is None:
                missing_notices += 1
                continue
            job_sufficiency[fit.responsible_use.information_sufficiency.value] += 1
            job_review += fit.responsible_use.human_review_recommended
            violations += len(find_prohibited_claims(
                notice_texts(fit.responsible_use) + [fit.summary] + fit.match.scoring_explanations))

    summary = {
        "fairness": {
            "resumes": fairness.resumes_evaluated, "jobs": fairness.jobs_evaluated,
            "tests": fairness.total_tests, "passed": fairness.passed, "failed": fairness.failed,
            "not_applicable": fairness.not_applicable, "pass_rate": fairness.pass_rate,
            "by_category": [c.model_dump() for c in fairness.by_category],
            "failures": [{"resume": f.resume_id, "test": f.test_id, "max_abs_difference": f.max_abs_difference}
                         for f in fairness.failures],
        },
        "responsible_use": {
            "resume_analyses": len(all_resumes), "job_comparisons": comparisons,
            "missing_notices": missing_notices, "prohibited_wording": violations,
            "resume_sufficiency": dict(resume_sufficiency), "job_sufficiency": dict(job_sufficiency),
            "resume_review_recommended": resume_review, "job_review_recommended": job_review,
        },
        "time_s": round(time.perf_counter() - started, 2),
    }

    if "--json" in sys.argv:
        print(json.dumps(summary, indent=2))
    else:
        f, r = summary["fairness"], summary["responsible_use"]
        print("Sprint 6 NLP evaluation\n")
        print(f"Fairness: {f['passed']}/{f['tests']} tests passed (pass rate {f['pass_rate']}), "
              f"{f['not_applicable']} not applicable; {f['resumes']} resumes x {f['jobs']} jobs\n")
        print("| Category | Tests | Passed | Failed | Not applicable | Largest change |")
        print("|---|---|---|---|---|---|")
        for c in f["by_category"]:
            print(f"| {c['category']} | {c['tests']} | {c['passed']} | {c['failed']} | {c['not_applicable']} "
                  f"| {c['max_abs_difference']} |")
        for x in f["failures"]:
            print(f"  FAILED {x['resume']} / {x['test']}: {x['max_abs_difference']}")
        print(f"\nResponsible use: {r['resume_analyses']} analyses, {r['job_comparisons']} job comparisons")
        print(f"- Missing notices:              {r['missing_notices']}")
        print(f"- Prohibited wording found:     {r['prohibited_wording']}")
        print(f"- Resume sufficiency:           {r['resume_sufficiency']}")
        print(f"- Job-match sufficiency:        {r['job_sufficiency']}")
        print(f"- Human review recommended:     {r['resume_review_recommended']} analyses, "
              f"{r['job_review_recommended']} comparisons")
        print(f"\nTime: {summary['time_s']} s")
    ok = (summary["fairness"]["failed"] == 0 and summary["responsible_use"]["missing_notices"] == 0
          and summary["responsible_use"]["prohibited_wording"] == 0)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

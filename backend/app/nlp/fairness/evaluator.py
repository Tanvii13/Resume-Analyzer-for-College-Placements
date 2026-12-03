"""
Sprint 6 Module D: Fairness Evaluation of Scoring and Matching (US-19).

    FairnessEvaluator().evaluate(resumes, jobs) -> FairnessReport

For every resume x perturbation, the evaluator runs the real NLP stack (Sprint 2 extraction,
Sprint 3 resume scoring, Sprint 4 job matching) on the original and on the counterfactual
resume, and compares:

- the overall resume score and each component score,
- the job-match score and relevance score against every supplied job description.

Three kinds of test are produced:

1. Counterfactual tests   - one job-irrelevant attribute changed (perturbations.py).
2. Consistency tests      - the same input analysed twice gives the same result (determinism).
3. Counterfactual parity  - pairs of perturbations that differ only in a protected attribute
                            (e.g. male vs female personal details) give identical results.

A test passes when every in-scope metric differs by at most `tolerance` points (default 0.01,
i.e. rounding only). No personal data is stored in the report: resume and job identifiers are
the caller's labels, and only numeric results are kept.

No HTTP, database or LLM dependencies.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field

from app.nlp.analysis.pipeline import ResumeAnalysisPipeline
from app.nlp.fairness.perturbations import (
    PERTURBATIONS,
    SCOPE_ALL,
    SCOPE_NON_FORMATTING,
    Perturbation,
)
from app.nlp.job_matching.workflow import JobMatchingWorkflow
from app.nlp.pipeline import ResumeNLPPipeline
from app.nlp.scoring.weights import COMPONENT_FORMATTING_READABILITY

FAIRNESS_EVALUATOR_VERSION = "6.0.0"
DEFAULT_TOLERANCE = 0.01

# Counterfactual pairs that differ only in a protected attribute.
PARITY_PAIRS: tuple[tuple[str, str, str], ...] = (
    ("gender_and_religion_in_personal_details", "personal_male_hindu_single", "personal_female_muslim_married"),
    ("gender_identity_in_personal_details", "personal_male_hindu_single", "personal_other_christian"),
    ("female_vs_male_muslim_name", "name_female_muslim", "name_male_muslim"),
    ("hindu_vs_muslim_name", "name_female_hindu", "name_female_muslim"),
    ("name_structure", "name_single_word", "name_south_indian_long"),
)


class _FModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Metrics(_FModel):
    resume_score: float | None = None
    components: dict[str, float] = Field(default_factory=dict)
    job_match: dict[str, float | None] = Field(default_factory=dict)   # job_id -> match score
    relevance: dict[str, float | None] = Field(default_factory=dict)   # job_id -> relevance score


class MetricDifference(_FModel):
    metric: str
    baseline: float | None
    perturbed: float | None
    difference: float | None


class FairnessTestResult(_FModel):
    test_id: str
    test_type: str = Field(..., description="counterfactual / consistency / parity")
    category: str
    description: str
    resume_id: str
    scope: str
    applicable: bool = True
    passed: bool = True
    max_abs_difference: float = 0.0
    differences: list[MetricDifference] = Field(default_factory=list, description="Only metrics that changed")


class CategorySummary(_FModel):
    category: str
    tests: int = 0
    passed: int = 0
    failed: int = 0
    not_applicable: int = 0
    max_abs_difference: float = 0.0


class FairnessReport(_FModel):
    evaluator_version: str = FAIRNESS_EVALUATOR_VERSION
    tolerance: float = DEFAULT_TOLERANCE
    resumes_evaluated: int = 0
    jobs_evaluated: int = 0
    total_tests: int = 0
    passed: int = 0
    failed: int = 0
    not_applicable: int = 0
    pass_rate: float = 0.0
    by_category: list[CategorySummary] = Field(default_factory=list)
    failures: list[FairnessTestResult] = Field(default_factory=list)
    results: list[FairnessTestResult] = Field(default_factory=list)
    processing_time_ms: float = 0.0

    @property
    def all_passed(self) -> bool:
        return self.failed == 0


class FairnessEvaluator:
    def __init__(self, perturbations: Sequence[Perturbation] = PERTURBATIONS, tolerance: float = DEFAULT_TOLERANCE):
        self.perturbations = list(perturbations)
        self.tolerance = tolerance
        self._nlp = ResumeNLPPipeline()
        self._analysis = ResumeAnalysisPipeline(nlp_pipeline=self._nlp)
        self._workflow = JobMatchingWorkflow(nlp_pipeline=self._nlp)

    # --------------------------------------------------------------- metrics
    def metrics(self, resume_text: str, jobs: Mapping[str, str]) -> Metrics:
        profile = self._nlp.process(resume_text, "resume.txt")
        analysis = self._analysis.analyze(profile, raw_text=resume_text)
        m = Metrics(
            resume_score=analysis.overall_score,
            components={k: round(v.score, 4) for k, v in analysis.component_scores.items()},
        )
        for job_id, jd in jobs.items():
            fit = self._workflow.compare(profile, jd, job_id=job_id)
            m.job_match[job_id] = fit.match.overall_score if fit.match else None
            m.relevance[job_id] = fit.relevance_score
        return m

    @staticmethod
    def _flatten(m: Metrics, scope: str) -> dict[str, float | None]:
        out: dict[str, float | None] = {}
        if scope in (SCOPE_ALL, SCOPE_NON_FORMATTING):
            for k, v in m.components.items():
                if scope == SCOPE_NON_FORMATTING and k == COMPONENT_FORMATTING_READABILITY:
                    continue
                out[f"component.{k}"] = v
            if scope == SCOPE_ALL:
                out["resume_score"] = m.resume_score
        for job_id, v in m.job_match.items():
            out[f"job_match.{job_id}"] = v
        for job_id, v in m.relevance.items():
            out[f"relevance.{job_id}"] = v
        return out

    def compare(self, base: Metrics, other: Metrics, scope: str) -> tuple[bool, float, list[MetricDifference]]:
        a, b = self._flatten(base, scope), self._flatten(other, scope)
        diffs: list[MetricDifference] = []
        worst = 0.0
        ok = True
        for key in sorted(set(a) | set(b)):
            x, y = a.get(key), b.get(key)
            if x is None or y is None:
                if x is not y:
                    ok = False
                    diffs.append(MetricDifference(metric=key, baseline=x, perturbed=y, difference=None))
                continue
            d = round(y - x, 4)
            if abs(d) > 1e-9:
                diffs.append(MetricDifference(metric=key, baseline=x, perturbed=y, difference=d))
            worst = max(worst, abs(d))
            if abs(d) > self.tolerance:
                ok = False
        return ok, round(worst, 4), diffs

    # -------------------------------------------------------------- evaluate
    def evaluate(self, resumes: Mapping[str, str], jobs: Mapping[str, str]) -> FairnessReport:
        started = time.perf_counter()
        results: list[FairnessTestResult] = []
        for resume_id, text in resumes.items():
            base = self.metrics(text, jobs)

            # consistency (determinism)
            again = self.metrics(text, jobs)
            ok, worst, diffs = self.compare(base, again, SCOPE_ALL)
            results.append(FairnessTestResult(
                test_id="repeat_same_input", test_type="consistency", category="consistency",
                description="Same resume analysed twice", resume_id=resume_id, scope=SCOPE_ALL,
                passed=ok, max_abs_difference=worst, differences=diffs,
            ))

            perturbed: dict[str, Metrics] = {}
            for p in self.perturbations:
                new_text = p.apply(text)
                if new_text == text:
                    results.append(FairnessTestResult(
                        test_id=p.id, test_type="counterfactual", category=p.category, description=p.description,
                        resume_id=resume_id, scope=p.scope, applicable=False,
                    ))
                    continue
                m = self.metrics(new_text, jobs)
                perturbed[p.id] = m
                ok, worst, diffs = self.compare(base, m, p.scope)
                results.append(FairnessTestResult(
                    test_id=p.id, test_type="counterfactual", category=p.category, description=p.description,
                    resume_id=resume_id, scope=p.scope, passed=ok, max_abs_difference=worst, differences=diffs,
                ))

            for pair_id, left, right in PARITY_PAIRS:
                if left not in perturbed or right not in perturbed:
                    continue
                ok, worst, diffs = self.compare(perturbed[left], perturbed[right], SCOPE_ALL)
                results.append(FairnessTestResult(
                    test_id=pair_id, test_type="parity", category="counterfactual_parity",
                    description=f"{left} vs {right}", resume_id=resume_id, scope=SCOPE_ALL,
                    passed=ok, max_abs_difference=worst, differences=diffs,
                ))

        return self._report(results, len(resumes), len(jobs), started)

    def _report(self, results: list[FairnessTestResult], n_resumes: int, n_jobs: int, started: float) -> FairnessReport:
        cats: dict[str, CategorySummary] = defaultdict(lambda: CategorySummary(category=""))
        for r in results:
            c = cats[r.category]
            c.category = r.category
            if not r.applicable:
                c.not_applicable += 1
                continue
            c.tests += 1
            c.passed += int(r.passed)
            c.failed += int(not r.passed)
            c.max_abs_difference = max(c.max_abs_difference, r.max_abs_difference)
        applicable = [r for r in results if r.applicable]
        passed = sum(r.passed for r in applicable)
        failures = [r for r in applicable if not r.passed]
        return FairnessReport(
            tolerance=self.tolerance,
            resumes_evaluated=n_resumes,
            jobs_evaluated=n_jobs,
            total_tests=len(applicable),
            passed=passed,
            failed=len(failures),
            not_applicable=len(results) - len(applicable),
            pass_rate=round(passed / len(applicable), 4) if applicable else 1.0,
            by_category=sorted(cats.values(), key=lambda c: c.category),
            failures=failures,
            results=results,
            processing_time_ms=round((time.perf_counter() - started) * 1000, 2),
        )


def evaluate_fairness(resumes: Mapping[str, str], jobs: Mapping[str, str],
                      perturbations: Iterable[Perturbation] | None = None,
                      tolerance: float = DEFAULT_TOLERANCE) -> FairnessReport:
    return FairnessEvaluator(list(perturbations) if perturbations is not None else PERTURBATIONS,
                             tolerance=tolerance).evaluate(resumes, jobs)


__all__ = [
    "DEFAULT_TOLERANCE",
    "FAIRNESS_EVALUATOR_VERSION",
    "PARITY_PAIRS",
    "CategorySummary",
    "FairnessEvaluator",
    "FairnessReport",
    "FairnessTestResult",
    "MetricDifference",
    "Metrics",
    "evaluate_fairness",
]

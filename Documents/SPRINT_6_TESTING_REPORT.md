# Sprint 6 – NLP Integration, Evaluation & Testing Report (Module E)

Resume Analyzer for College Placements · EPIC 6 Security, Privacy & Responsible Use
(US-16 role-aware data handling, US-17 student data privacy, US-18 responsible use of automated
results, US-19 fairness of scoring and matching)

Branch: `fix/nlp-merge-cleanup`, brought up to date with `main` (which contains Modules A and B).

## 1. Summary

| Module | Status |
|---|---|
| A – Role-aware data handling & privacy boundaries (US-16) | Done earlier; regression-tested here |
| B – Student resume data privacy (US-17) | Done earlier; regression-tested here |
| C – Responsible use of automated results (US-18) | **Done** – `NLP_SPRINT_6_MODULE_C_RESPONSIBLE_USE_GUIDE.md` |
| D – Fairness evaluation of scoring and matching (US-19) | **Done** – `NLP_SPRINT_6_MODULE_D_FAIRNESS_REPORT.md` |
| E – Integration, evaluation & testing | **Done** – this report |

## 2. What changed

| Area | Files |
|---|---|
| Module C (new) | `app/nlp/responsible_use/{schemas,builder}.py` |
| Module C wiring | `analysis/{pipeline,schemas}.py`, `job_matching/{workflow,ranking_schemas,opportunity_ranker,resume_job_matcher}.py`, `staff_insights/{builder,schemas}.py`, `placement_reports/builder.py`, `scoring/schemas.py` (descriptions only) |
| Module D (new) | `app/nlp/fairness/{perturbations,evaluator}.py`, `scripts/evaluate_nlp_sprint6.py` |
| Module D fixes | `extractors/contact.py`, `scoring/section_scoring.py`, `formatting/rules.py`, `sections/{patterns,__init__}.py`, `job_matching/resume_job_matcher.py` |
| Package exports | `app/nlp/__init__.py` |
| Tests (new) | `tests/nlp/test_sprint6_responsible_use.py` (64), `test_sprint6_fairness.py` (41), `test_sprint6_integration.py` (55), `fixtures/sprint6/regression_baseline.json` |
| Unrelated blocker fixed | `app/routers/resumes.py`: one mis-indented docstring (from the Sprint 7 backend commit) made the module a syntax error, so no backend test could be collected |

## 3. Test results

| Suite | Result |
|---|---|
| NLP tests (`backend/tests/nlp`), Sprints 2–6 | **873 passed** (713 before; 160 new) |
| Whole backend except NLP, no database | 208 passed, 16 failed – all 16 need `DATABASE_URL` (PostgreSQL not available in the test environment); 0 collected before the `resumes.py` fix |
| Frontend (`frontend/tests`) | **95 passed** |
| `scripts/evaluate_nlp_sprint4.py` | Identical metrics before and after |
| `scripts/evaluate_nlp_sprint5.py` | 19/19, 13/13, 0 privacy leaks, deterministic |
| `scripts/evaluate_nlp_sprint6.py` | Fairness 256/256; 0 missing notices; 0 prohibited sentences |
| Lint (`ruff`) | Clean for all new files |

### 3.1 Sprint 6 requirement checks

| Requirement | How it was tested | Result |
|---|---|---|
| Integrate privacy, responsible-use and fairness improvements | `Sprint5Workflow` batch of 13 resumes × 3 jobs: every analysis, job fit and staff view carries a notice; staff view still passes the Module A identity audit; report is still aggregate-only | Pass |
| US-16 / US-17 still hold | Notices contain no name, email, phone or links (`assert_staff_safe`); `repr()` still hides contact data; a failing notice builder whose exception contains an email does not leak it | Pass |
| US-18 | 64 tests: notice on every output, ability/probability wording audit on every generated sentence, factor explanations, limitations, insufficient/limited detection (sparse, empty, unreadable, no raw text, scoring failure, vague JD), boundary review, staff guidance | Pass |
| US-19 | 41 tests: regression test for each of F1–F6, full counterfactual suite (zero change), parity pairs, a deliberately biased scorer is detected | Pass |

### 3.2 Regression and consistency (Sprints 1–5)

| Check | Result |
|---|---|
| All Sprint 2–5 NLP tests unchanged and passing | 713 / 713 |
| Resume scores vs `main` (21 fixtures) | 20 identical; 1 changed by F1 (4.30 → 5.55) |
| Job matches vs `main` (168 pairs) | 126 identical; 42 changed by F4/F5; **no fit tier or suitability changed** |
| Recorded Sprint 6 baseline | `test_sprint6_integration.py` pins all 21 scores and 168 job results (±0.01) |
| Determinism | Same input → identical output (also 8 consistency tests in Module D) |

### 3.3 Backward compatibility

| Check | Result |
|---|---|
| `Sprint3AnalysisResult`, `JobFitReport` keys | Sprint 5 keys unchanged; only `responsible_use` added |
| `to_backend_jd_match`, `to_backend_jd_compare`, `to_backend_response` | Same keys as before |
| `module_status`, `stage_status` | Same keys as before |
| Stored pre-Sprint 6 results | Validate with `responsible_use = None` |
| Historical reprocessing (Sprint 5 Module C) | Works; reprocessed results gain a notice |
| `CANONICAL_SECTIONS` | Still the 10 Sprint 2 sections (`additional_info` is extra and unscored) |

## 4. Remaining issues

1. **Backend database tests** – 16 backend tests need a running PostgreSQL; they were not run
   here and should be run in an environment with `DATABASE_URL` set.
2. **Fairness data** – the counterfactual suite uses 8 synthetic resumes. It shows the rules ignore
   the tested attributes but is not a population-level audit; that needs real, consented data.
3. **File extraction** – fairness of PDF/DOCX text extraction (layouts, scans) is outside the NLP
   layer and untested here.
4. **Wording audit** – pattern-based; it catches the listed phrasings, not every possible one.
5. **Eligibility** – the job notice flags possible eligibility failures for confirmation, but the
   NLP layer can only read what the resume says (e.g. graduation year).
6. Two backend files (`app/database.py`, `app/routers/auth.py`) start with a UTF-8 BOM. Python
   accepts it, but some tools do not.

## 5. Backend integration requirements

1. **Pass the notice through.** Add an optional `responsible_use` object to the resume-analysis,
   JD match/compare, opportunity-recommendation and staff-view responses (from
   `result.responsible_use` / `fit.responsible_use` / `report.responsible_use`). Existing fields
   stay as they are.
2. **Respect `show_score_as_assessment`.** When it is `false`, show "Not enough information to
   assess" (with `missing_information`) instead of the number and label.
3. **Route review flags.** When `human_review_recommended` is `true`, surface
   `human_review_reasons` to the placement officer (Sprint 6 governance / officer-review
   tables). Never use a score or `is_suitable` as an automatic rejection.
4. **Store and reload.** Persist the notice with the analysis JSON. Old rows without it load
   unchanged; reprocess them to add one.
5. **Do not pass protected attributes to NLP.** The NLP layer never extracts gender, religion,
   marital status or DOB. The backend must not add them to NLP inputs or join them onto NLP
   outputs; any demographic audit (e.g. `fairness_persistence_service`) must use them only on the
   backend side, on de-identified results.
6. **CI.** Run `pytest tests/nlp` and `python scripts/evaluate_nlp_sprint6.py` (exit code 1 on any
   fairness failure, missing notice or prohibited wording).

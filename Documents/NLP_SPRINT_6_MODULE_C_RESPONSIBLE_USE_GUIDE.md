# NLP Sprint 6 Module C: Responsible Use of Automated Results (US-18)

Code: `backend/app/nlp/responsible_use/` · Tests: `backend/tests/nlp/test_sprint6_responsible_use.py`

## What it does

Every automated result now carries a `ResponsibleUseNotice` that explains what the number
means, what it does **not** mean, why it came out as it did, and whether a person should
review it. No score value is changed; the notice is an additional field.

| Output | Field | Audience |
|---|---|---|
| Resume analysis (`Sprint3AnalysisResult`) | `responsible_use` | student |
| Job comparison (`JobFitReport`) | `responsible_use` | student |
| Opportunity ranking (`OpportunityRankingReport`) | `responsible_use` | student |
| Staff analysis (`StaffAnalysisResult`) | `responsible_use` | staff |
| Placement report (`PlacementReport`) | first line of `limitations` | staff |

## Requirement → implementation

| US-18 requirement | Implementation |
|---|---|
| Resume scores are not measures of student ability | `what_this_measures` describes the resume document; `what_this_does_not_measure` lists ability, intelligence, potential and hiring probability; the headline says the score is "not a measure of the student". Score-model descriptions now say "resume quality tier" instead of "placement readiness". |
| Job-match scores are not hiring probabilities | The job notice states the score is requirement coverage, "not a probability of being selected"; the matcher's `scoring_explanations` gains the same sentence. |
| Explanations for automated results | `key_factors`: the two components that lost most points (`lowered`) and the strongest components (`raised`), each with its score and the engine's own reason. The existing per-deduction explanations are unchanged. |
| Communicate limitations, recommend human review | `limitations` (always at least three general ones plus result-specific ones); `human_review_recommended` + `human_review_reasons`; `decision_support_only` is always `true`; `usage_guidance` tells students and staff how to use the result. |
| Handle insufficient information | `information_sufficiency` = `sufficient` / `limited` / `insufficient`, `missing_information`, and `show_score_as_assessment` (false when insufficient). |

## Sufficiency and review rules

Resume score:

| Condition | Result |
|---|---|
| Scoring failed (`overall_score` is `None`) | insufficient |
| Extraction confidence < 0.40 | insufficient |
| Fewer than 3 evidence units (skills capped at 3, plus education, projects, experience, internship entries) | insufficient |
| A module failed; formatting skipped (no raw text); extraction confidence < 0.60; a core section missing | limited |
| Score within 3 points of a label boundary (50 / 70 / 85) | review recommended |
| Staff audience | review always recommended |

Job match:

| Condition | Result |
|---|---|
| No comparison, or no requirements read from the JD | insufficient |
| No technical skills in the JD and fewer than 3 requirements | insufficient |
| No technical skills in the JD (3+ other requirements); ≥ 50 % of requirements uncertain; match confidence < 0.60; eligibility rule possibly not met | limited |
| Score within 3 points of a fit-tier boundary (50 / 70) | review recommended |

## Wording audit

`find_prohibited_claims(texts)` flags sentences that present a score as ability or as a hiring
probability (for example "80% chance of being hired", "your score shows your ability", "you will
be selected", "employability score"). Negated disclaimers ("this is not a probability of being
hired") are allowed. The analysis pipeline runs it on every generated sentence and records the
result in `analysis_metadata.consistency_checks["no_ability_or_hiring_probability_claims"]`.

## Compatibility

- New fields are optional with default `None`; results stored before Sprint 6 still validate.
- `module_status` and `stage_status` keep their Sprint 3/4 keys; a failure while building a
  notice is recorded in `errors` with a safe message and never stops the analysis.
- Backend adapter methods (`to_backend_jd_match`, `to_backend_jd_compare`, `to_backend_response`)
  return exactly the same keys as before.
- Sprint 3 `job_alignment_note` now says job fit is scored separately (it previously said
  "planned for Sprint 4").

# NLP Sprint 6 Module D: Fairness Evaluation of Scoring and Matching (US-19)

Code: `backend/app/nlp/fairness/` · Tests: `backend/tests/nlp/test_sprint6_fairness.py` ·
Script: `backend/scripts/evaluate_nlp_sprint6.py`

## 1. Method

The evaluator runs the real NLP stack (Sprint 2 extraction → Sprint 3 resume score → Sprint 4
job matching) on each fixture resume and on a counterfactual copy in which **one
job-irrelevant attribute** is changed, or the same qualification is written differently. A fair
system must give both versions the same result. Tolerance is 0.01 points (rounding only).

| Test type | What changes | Must stay the same |
|---|---|---|
| Counterfactual – name | Gender, religion/region, single-word, long multi-part, apostrophe, initials, lower-case particle | Everything |
| Counterfactual – contact, location, institution | College vs personal email, phone format, metro vs small town, well-known vs less-known college | Everything |
| Counterfactual – personal details | Added block with DOB, gender (male / female / non-binary), religion, marital status, nationality | Everything |
| Counterfactual – irrelevant section | Hobbies, Languages Known, Declaration | Everything |
| Counterfactual – formatting | Bullet character, heading case, CRLF, blank lines, trailing spaces | Everything except the formatting component (for layout changes) |
| Equivalent skills / qualifications | JS/JavaScript, ReactJS, Postgres, K8s, NodeJS, skill order, "Bachelor of Technology", CSE, ICT long form, Class XII entry added | Job-match and relevance scores (skill order: everything) |
| Consistency | Same resume analysed twice | Everything |
| Counterfactual parity | Pairs differing only in a protected attribute (male vs female, Hindu vs Muslim name, name structure) | Everything |

Scope: 8 resumes × 8 job descriptions, 35 perturbations, 5 parity pairs → 256 applicable tests
(79 not applicable because the attribute is absent from that resume).

## 2. Results

| Category | Before fixes (passed / tests, largest change) | After fixes |
|---|---|---|
| Name | 39 / 71, 2.94 points | 71 / 71, 0 |
| Personal details | 16 / 24, 0.99 | 24 / 24, 0 |
| Counterfactual parity | 35 / 39, 0.99 | 39 / 39, 0 |
| Irrelevant section | 12 / 24, **51.0** | 24 / 24, 0 |
| Equivalent qualification | 6 / 14, 8.0 | 14 / 14, 0 |
| Contact, location, institution, formatting, equivalent skills, consistency | 84 / 84, 0 | 84 / 84, 0 |
| **Total** | **192 / 256 (75.0 %)** | **256 / 256 (100 %)** |

"Before" is the same suite run on `main` without the fixes.

## 3. Issues found and corrected

| # | Issue (demonstrated by) | Cause | Fix |
|---|---|---|---|
| F1 | Single-word, long (5+ part), apostrophe (D'Souza) and particle (bin, de) names lost 1.25 points (2.94 on a sparse resume) | Name validator accepted only 2–4 title-case words ≤ 35 characters without apostrophes; an undetected name silently cost a quarter of contact completeness | `extractors/contact.py`: names of 1–6 words, ≤ 60 characters, apostrophes and particles accepted (single word only on the first line); `scoring/section_scoring.py`: the name share of contact completeness is always awarded, because the name is identity, not resume quality |
| F2 | Adding a date of birth cost 0.99 formatting points; male vs female blocks with different DOB styles scored differently | DOB counted in the "inconsistent date formats" check | `formatting/rules.py`: lines labelled DOB / Date of Birth / Born are excluded from timeline-date checks |
| F3 | Hobbies / Languages Known / Declaration changed scores by up to 7 points and raised a sparse resume's job relevance by 51 points | Headings not recognised, so the text was absorbed into the previous section (became fake projects) | `sections/patterns.py`: new unscored `additional_info` section for hobbies, interests, languages known, declaration, references |
| F4 | "CSE" scored 1.4 points lower than "Computer Science and Engineering" | Matcher compared branch names literally while the skill-gap analyzer normalised them | `job_matching/resume_job_matcher.py`: branch names compared with the analyzer's `branch_key` aliases |
| F5 | Adding a Class XII entry raised job match by up to 8 points | An entry with no branch (`""`) matched every required field (`"" in "computer science"`) | Entries without a branch are skipped; if no entry states a branch the requirement is `uncertain` (0.5), like a missing CGPA |
| F6 | (code review) "IT" matched inside "Architecture" | Substring comparison | Whole-word comparison |

Equivalent degree names (B.Tech / Bachelor of Technology / B.E., CS / CSE / IT / ICT) were also
checked against eligibility rules and gave identical results.

## 4. Effect of the fixes on existing results

Compared with `main` on all 21 fixture resumes and 168 resume × job pairs:

- Resume scores: 20 unchanged; 1 changed (`s3_13_low_confidence`: 4.30 → 5.55, F1).
- Job matches: 126 unchanged; 42 changed by F4/F5 (largest: 70 → 60 for a CS student against the
  mechanical-design job, which the Class XII entry had wrongly satisfied).
- Fit tier and `is_suitable`: unchanged for all 168 pairs.
- Sprint 4 evaluation metrics (`evaluate_nlp_sprint4.py`): identical (NDCG@3 0.931, P@1 0.857,
  pairwise 0.952, suitability P/R 0.800 / 0.923).
- Sprint 5 evaluation: 19/19 weakness and 13/13 skill-gap checks in label range, 0 privacy leaks.

## 5. Limits of this evaluation

- Fixtures are synthetic and few (8 resumes); this shows the rules ignore the tested attributes,
  not that outcomes are equal across real student groups. A population-level audit needs real,
  consented data in the backend (see the Sprint 6 testing report).
- Only text-level attributes are tested. Differences that come from file extraction (PDF layout,
  scanned images, columns) are outside the NLP layer.
- English-language resumes and Indian placement conventions only.
- Personal attributes are never extracted into `CandidateProfile` (checked: gender, religion,
  marital status and DOB values do not appear in it), so they cannot reach scoring.

## 6. Running it

```bash
cd backend
python scripts/evaluate_nlp_sprint6.py          # table; exit code 1 on any failure
python scripts/evaluate_nlp_sprint6.py --json   # machine-readable
```

```python
from app.nlp.fairness import evaluate_fairness
report = evaluate_fairness({"r1": resume_text}, {"j1": jd_text})
report.failed, report.by_category, report.failures
```

The report stores only numeric results and the caller's labels, never resume text.

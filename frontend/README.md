# Resume Analyzer for College Placements - Frontend

**IT314 - Software Engineering | Group 26**

A Flask web application that helps students upload and understand their resumes, review a preliminary readiness score, identify improvement areas, and compare their skills with job descriptions and sample opportunities. Placement staff can view summary reports and record their own reviews. Administrators manage access, retention, and fairness checks.

This README covers **Sprints 1-7** and describes the current frontend code, including its implementation limits.

## Contents

- [Application scope](#application-scope)
- [Technology stack](#technology-stack)
- [Setup and running](#setup-and-running)
- [Accounts and permissions](#accounts-and-permissions)
- [Project structure](#project-structure)
- [Sprint summary](#sprint-summary)
- [Sprint 1 - User Access and Resume Upload](#sprint-1---user-access-and-resume-upload)
- [Sprint 2 - Resume Analysis and Scoring](#sprint-2---resume-analysis-and-scoring)
- [Sprint 3 - Feedback and Explainability](#sprint-3---feedback-and-explainability)
- [Sprint 4 - Job and Internship Matching](#sprint-4---job-and-internship-matching)
- [Sprint 5 - Placement Staff Access and Reporting](#sprint-5---placement-staff-access-and-reporting)
- [Sprint 6 - Security, Privacy, and Responsible Use](#sprint-6---security-privacy-and-responsible-use)
- [Sprint 7 - System Quality and Maintainability](#sprint-7---system-quality-and-maintainability)
- [Application routes](#application-routes)
- [Testing](#testing)
- [Configuration](#configuration)
- [UI and accessibility](#ui-and-accessibility)
- [Demonstration walkthrough](#demonstration-walkthrough)
- [Known limitations and remaining work](#known-limitations-and-remaining-work)
- [Troubleshooting](#troubleshooting)

## Application scope

The `frontend/` directory is a standalone, server-rendered Flask application. It includes its own authentication, resume parsing, scoring, matching, staff views, and administrative functions.

- `app.py` handles requests, permissions, application records, scoring, and matching.
- `resume_parser.py` validates files, extracts text, identifies sections, and extracts contact details.
- `fairness.py` checks whether changing selected personal details changes scoring or matching results.
- Jinja2 templates render the pages; CSS and JavaScript provide presentation and interaction.

The main student workflow is:

```text
Register / log in
    -> Give consent and upload a resume
    -> Validate the file and extract readable text
    -> Identify sections, contact details, and known skills
    -> Display the readiness checklist, score, and explanations
    -> Optionally compare a job description or view sample opportunities
    -> Improve the resume outside the app and upload it again
```

**Storage:** Account records, resume metadata, reviews, and logs are held in memory and reset when the Flask process restarts. Uploaded files are stored separately on disk under `frontend/uploads/`. A restart does not automatically remove those files.

**Backend relationship:** The repository also contains a separate FastAPI backend. This Flask application's current routes do not call that backend or use its PostgreSQL persistence. Backend NLP features should not be assumed to be available in the frontend merely because they exist elsewhere in the repository.

## Technology stack

| Component | Technology / purpose |
|---|---|
| Application server | Python and Flask |
| Page rendering | Jinja2 |
| Presentation | HTML, CSS, and JavaScript |
| Password handling | Werkzeug password hashing |
| PDF text extraction | `pypdf` |
| DOCX extraction | `python-docx` |
| Automated tests | `pytest` and the Flask test client |
| Current application storage | Python dictionaries/lists and private uploaded files |

Install the dependencies listed in [requirements.txt](requirements.txt). No Node.js build step is required for this frontend.

## Setup and running

Run these commands from the repository root.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r frontend/requirements.txt
cd frontend
python app.py
```

### Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r frontend/requirements.txt
cd frontend
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). Stop the server with `Ctrl+C`.

The upload directory is created automatically. Running this frontend does not require starting the separate backend or configuring a database.

`python app.py` enables Flask debug mode for local development. The source also contains a development secret and seeded demonstration accounts; configure these appropriately before any deployment.

## Accounts and permissions

### Local demonstration accounts

| Role | Email | Password | Login role tab |
|---|---|---|---|
| Student | Create an account using **Sign Up** | Your chosen password | Student |
| Placement officer | `officer@dau.ac.in` | `Password@123` | Placement Officer |
| Administrator | `admin@dau.ac.in` | `Password@123` | Admin |

There is no seeded student or career counselor account. Registration creates student accounts only. An administrator can change an existing account's role through the **Access** page; there is no separate staff-account creation form.

Choose the role tab that matches the account. A correct password with the wrong role tab is rejected. Registration checks email format, but does not verify university ownership or send a verification email.

### Permission matrix

| Action | Student | Placement officer | Career counselor | Admin |
|---|---|---|---|---|
| Upload resumes and use job matching | Yes | No | No | No |
| View staff dashboard and student analysis | No | Yes | Yes | Yes |
| Record a human student review | No | Yes | Yes | Yes |
| Change roles or account status | No | No | No | Yes |
| Run fairness checks and review issues | No | No | No | Yes |
| View administrative data logs and purge expired records | No | No | No | Yes |

These permissions are enforced by `PERMISSIONS`, `can()`, and `permission_required()` in `app.py`. Own-resume pages and deletion additionally use ownership lookup. Personal-data export and fairness-concern reporting require login. The privacy notice is public.

## Project structure

```text
frontend/
|-- app.py                       # Flask routes, permissions, scoring, matching, records
|-- resume_parser.py             # File validation, extraction, sections, contact details
|-- fairness.py                  # Personal-detail variation checks
|-- requirements.txt
|-- pytest.ini
|-- README.md
|-- Group-26_UI.fig              # UI design artifact
|-- templates/
|   |-- base.html
|   |-- landing.html
|   |-- register.html
|   |-- login.html
|   |-- dashboard.html
|   |-- resume.html
|   |-- matching.html
|   |-- staff_dashboard.html
|   |-- staff_students.html
|   |-- staff_analysis.html
|   |-- admin_access.html
|   |-- admin_fairness.html
|   |-- admin_data.html
|   |-- privacy.html
|   |-- error.html
|   `-- _*.html                  # Shared navigation, notices, and other partials
|-- static/
|   |-- css/
|   |   |-- style.css
|   |   |-- landing.css
|   |   `-- liquid.css
|   `-- js/main.js
|-- sample_resumes/
|   |-- sample_resume.pdf
|   |-- sample_resume.docx
|   |-- scanned_resume.pdf
|   |-- fake_resume.pdf
|   `-- protected_resume.pdf
|-- tests/
|   |-- conftest.py
|   |-- test_sprint1.py
|   |-- test_sprint6.py
|   `-- test_sprint7.py
`-- uploads/                    # Created at runtime; not served as static content
```

Uploaded resumes can contain personal information. Keep runtime uploads out of source control; the directory's private web location does not itself exclude files from Git.

## Sprint summary

Sprint names, story IDs, and requirement IDs follow the repository's [Epics.md](../Epics.md).

| Sprint | Focus | Stories | Current frontend scope |
|---|---|---|---|
| 1 | User access and resume upload | US-01 to US-04 | Registration, login, upload, parsing, and error handling |
| 2 | Resume analysis and scoring | US-05 to US-07 | Keyword skill groups, five-item checklist, score out of 100 |
| 3 | Feedback and explainability | US-08 to US-10 | Basic criterion feedback; advanced insight cards remain pending |
| 4 | Job / internship matching | US-11 to US-13 | Job-description comparison and ranked sample opportunities |
| 5 | Placement staff access and reporting | US-14 to US-15 | Student analysis, dashboard metrics, and summary tables |
| 6 | Security, privacy, and responsible use | US-16 to US-19 | Role checks, consent, retention, human reviews, and fairness tools |
| 7 | System quality and maintainability | US-20 | Separated helpers and frontend regression / edge-case tests |

The sections below describe current behavior rather than claiming that every acceptance criterion or non-functional requirement has been fully verified.

## Sprint 1 - User Access and Resume Upload

**Goal:** Provide account access, accept supported resumes, and explain invalid or unreadable files.

**Requirements:** FR-16, FR-01, NFR-01, FR-02, FR-14, NFR-06.

| Story | Current behavior | Main implementation |
|---|---|---|
| US-01 - User login and account access | Student registration, role-aware login, logout, protected pages, and remember-device option | `register()`, `login()`, `logout()`, `login_required`; login and registration templates |
| US-02 - Upload resume | Student-only PDF/DOCX upload, size checks, and storage under a random name | `upload()`, `student_required`, `validate_file()`; `dashboard.html` |
| US-03 - Parse uploaded resume | Readable text, contact details, section detection, word/page information, and missing-section warnings | `parse_resume()`, `extract_text()`, `split_sections()`, `extract_contact()`; `resume.html` |
| US-04 - Handle invalid resume | Record a failed attempt, show an error code and explanation, and allow retry | `ResumeParseError`, `upload_failed()`, upload error panel |

### File processing

1. Check consent before the first upload, as added in Sprint 6.
2. Validate the filename, extension, non-empty content, maximum size, and file signature.
3. Store the file in `uploads/` under a random UUID-based filename.
4. Extract text from PDF pages or DOCX paragraphs and tables.
5. Reject unreadable or password-protected files and text shorter than the parser's minimum of 50 characters.
6. Identify sections and contact details; save the parsed record in memory.

The file limit is **5 MiB (`5 * 1024 * 1024` bytes)**, displayed in the UI as **5 MB**. Missing sections produce warnings rather than making an otherwise readable file invalid. A stored file is removed when parsing fails.

### Upload error codes

| Code | Condition / recovery |
|---|---|
| `ERR_CONSENT_REQUIRED` | Agree to the stated resume use before the first upload |
| `ERR_NO_FILE` | Select a file with a filename and extension |
| `ERR_FILE_TYPE` | Upload a supported PDF or DOCX |
| `ERR_EMPTY_FILE` | Choose a non-empty document |
| `ERR_FILE_TOO_LARGE` | Reduce the file to the upload limit |
| `ERR_FILE_CORRUPT` | The file signature does not match the selected format |
| `ERR_PASSWORD_PROTECTED` | Remove PDF password protection before uploading |
| `ERR_UNREADABLE` | Export a readable PDF/DOCX and retry |
| `ERR_NO_TEXT` | Use a text-based document with enough readable content |

**Tests:** `tests/test_sprint1.py` covers access, registration validation, uploads, parsing, ownership checks, and invalid-file cases. Sprint 6 and 7 tests add related security and edge cases.

## Sprint 2 - Resume Analysis and Scoring

**Goal:** Show recognizable skills, a transparent placement-readiness checklist, and a preliminary overall score.

**Requirements:** FR-03, FR-04, DR-01, FR-05, NFR-04, NFR-08.

| Story | Current behavior | Main implementation |
|---|---|---|
| US-05 - Extract skills from resume | Detect known keywords and show them in skill groups | `SKILL_KEYWORDS`, `analyze_resume()`; `resume.html` |
| US-06 - Analyse resume for placement preparation | Evaluate five checklist criteria | `analyze_resume()`; assessment checklist |
| US-07 - Get an overall resume score | Sum passed criteria into a score out of 100 | `analyze_resume()`; score display |

Skills are grouped into **Programming**, **Frameworks & tools**, **Data & AI**, and **Professional**. Matching is case-insensitive and uses keyword boundaries against detected section content.

### Actual scoring rules

| Criterion | Pass condition | Points |
|---|---|---|
| Core resume sections | Both Education and Skills section headings are detected | 20 |
| Projects | A Projects section is detected | 20 |
| Experience | An Experience / internship section is detected | 20 |
| Contact details | Both an email address and a phone number are extracted | 20 |
| Relevant skills | At least three known skills are detected | 20 |
| **Maximum** | All five criteria pass | **100** |

```text
Score = 20 x number of passed criteria
```

| Score | Displayed summary |
|---|---|
| 80-100 | Strong foundations |
| 60 | Good starting point |
| 0-40 | Several areas to strengthen |

Because the current score changes in steps of 20, these are the possible summary ranges. Section checks detect headings; they do not establish the quality or truth of the content beneath those headings.

The score is a preliminary rule-based checklist, not a validated hiring prediction.

**Tests:** There is no dedicated `tests/test_sprint2.py`. Existing fairness tests exercise scoring consistency, and regression tests cover related journeys; these do not establish complete US-05 to US-07 test coverage.

## Sprint 3 - Feedback and Explainability

**Goal:** Explain the analysis and help students identify improvements.

**Requirements:** FR-06, FR-07, FR-11, NFR-05, NFR-08.

| Story | Current frontend behavior |
|---|---|
| US-08 - Identify areas that need improvement | Show missing-section warnings and failed readiness criteria |
| US-09 - Get resume improvement suggestions | Display basic criterion-specific advice, such as adding clear headings, contact details, projects, or relevant experience |
| US-10 - Understand the score and recommendations | Display criterion explanations, the preliminary score method, and responsible-use guidance |

The basic feedback comes from `analyze_resume()` and is rendered in `templates/resume.html` and the staff analysis template.

### Advanced analysis status

The resume template also contains **Detailed Resume Insights** cards for:

- Resume scoring with component breakdowns.
- Formatting analysis.
- Content quality.
- Prioritized improvement areas.

These cards currently display **Analysis pending**. `view_resume()` does not supply advanced backend analysis to them. The separate backend contains richer analysis and suggestion services, but this frontend does not integrate those results yet.

**Tests:** There is no dedicated `tests/test_sprint3.py`, and advanced insight rendering is not established as implemented by the existing frontend tests.

## Sprint 4 - Job and Internship Matching

**Goal:** Compare a student's resume with job requirements and show skill matches and gaps.

**Requirements:** FR-08, FR-09, FR-10, DR-02, DR-03, DR-04.

| Story | Current behavior | Main implementation |
|---|---|---|
| US-11 - Compare resume with a job description | Select a parsed resume and submit a pasted job description | `matching()`, `compare_skills()`; `matching.html` |
| US-12 - Find relevant job or internship opportunities | Rank three built-in sample opportunities by match percentage | `OPPORTUNITIES`, `matching()` |
| US-13 - View matching and missing skills | Show required, matched, and missing keywords with a percentage | `compare_skills()`; match-result template |

### Matching method

1. Find known skill keywords in the job description.
2. Find which of those keywords also occur in the selected resume's section text.
3. Mark the remaining recognized requirements as missing skills.
4. Calculate:

```text
Match percentage = round(100 x matched recognized skills / recognized required skills)
```

If the job description contains no recognized required skills, the result is **0%**. A comparison requires a parsed resume and a non-empty job description. Sample opportunities are ranked by descending match percentage, with title used to break ties.

The three built-in roles are **Software Engineering Intern**, **Junior Data Analyst**, and **Frontend Developer Intern**. They are demonstration entries, not a live vacancy feed. This frontend does not perform semantic matching or distinguish required from preferred skills.

**Tests:** `tests/test_sprint7.py` includes matching with and without a resume. `tests/test_sprint6.py` checks matching-factor consistency and sensitivity to personal-detail changes. There is no dedicated `tests/test_sprint4.py`.

## Sprint 5 - Placement Staff Access and Reporting

**Goal:** Provide authorized placement staff with student analysis and aggregate preparation reports.

**Requirements:** FR-12, FR-13, DR-05, DR-07.

| Story | Current behavior | Main implementation |
|---|---|---|
| US-14 - View student resume analysis | List students, open available parsed resumes, and see scores, skills, and checklist feedback | `staff_students()`, `staff_resume_analysis()`; staff student and analysis templates |
| US-15 - View placement dashboard and reports | Display counts, average readiness score, common skills, and common improvement areas | `staff_dashboard()`; `staff_dashboard.html` |

The dashboard displays:

- Registered student count.
- Students with at least one successfully parsed resume.
- Total successfully parsed resumes.
- Average score using each student's latest successfully parsed resume.
- The ten most common detected skills and ten most common failed criteria.

Students without a successfully parsed resume do not contribute a score to the average. Staff student lists are sorted by name. Reports are displayed as on-screen metrics and tables; this frontend does not implement PDF/CSV report export.

Sprint 6 adds access logging, a protected analysis view, and human reviews. Staff can still see the student's name and account email; the view is not fully anonymous.

**Tests:** Sprint 6 tests exercise staff permissions and privacy. Sprint 7 tests cover dashboard redirection, missing students/resumes, and invalid review requests. There is no dedicated `tests/test_sprint5.py`.

## Sprint 6 - Security, Privacy, and Responsible Use

**Goal:** Apply role-based access, protect resume information, keep decisions with people, and investigate unfair results.

**Requirements:** FR-15, NFR-03, NFR-07, NFR-09, DR-06, DR-07, DR-08, DR-09.

| Story | Current behavior | Main implementation |
|---|---|---|
| US-16 - Manage role-based access | Permission checks, account activation, role changes, CSRF checks, login throttling, and idle-session handling | `PERMISSIONS`, `permission_required()`, `admin_update_user()`, `security_checks()` |
| US-17 - Protect student resume data | Consent, private file storage, ownership checks, protected staff views, access logs, personal-data export, deletion, and retention | `upload()`, `find_resume()`, `log_access()`, `download_my_data()`, `delete_resume()`, `purge_expired()` |
| US-18 - Keep automated results as supporting information | Advisory notices and separately recorded human reviews | `_assist_note.html`, `REVIEW_OPTIONS`, `save_review()` |
| US-19 - Check scoring and matching for fairness | Re-analysis with altered personal details, issue reporting, and admin review | `fairness.py`, `admin_run_fairness()`, `report_concern()`, `admin_resolve_issue()` |

### Access and session controls

- Passwords are hashed with Werkzeug.
- Sessions use Flask's signed cookies with HTTP-only and SameSite settings.
- An account with five recent credential failures must wait until failures leave the ten-minute window before another login is accepted.
- Sessions without **Remember this device** expire after 30 idle minutes; remembered sessions use the configured seven-day lifetime.
- POST forms are checked for a session CSRF token.
- Current role and active status are checked as requests are processed.
- Admin access changes cannot remove the last active admin; the admin UI also prevents changing one's own access.
- Responses include frame, content-type, referrer, and content-security-policy protections. Authenticated responses receive `Cache-Control: no-store`.

### Privacy and retention

- Consent is requested before the student's first upload in the current in-memory account state.
- Staff analysis pages omit the extracted resume phone number, profile links, and full resume text.
- Opening a student's analysis as staff records an access event that the student can view.
- **Download all my data** returns selected account fields, resume metadata, section names, extracted contact details, reviews, and staff-view history as JSON. It does not download the original resume files or full extracted text.
- Deleting a resume removes its uploaded file, resume record, and associated review. Access and audit logs are separate records and are not erased by `delete_resume_record()`.
- Retention defaults to 365 days and can be configured with `RETENTION_DAYS`.
- Expiry cleanup is request-driven, checked at most once an hour, and can also be triggered by an admin. There is no independent background scheduler in this frontend.

### Human reviews

Authorized staff can save one current review per resume, including reviewer name, time, and an optional note. Saving again replaces the current review rather than creating a full review history.

Available review decisions are:

- Not reviewed yet.
- Ready for placement drives.
- Needs support before drives.
- Follow up with student.

The application does not automatically reject or shortlist students based on their scores.

### Fairness checks

The check changes selected personal details in copies of resume text and compares the resulting score, checklist, detected skills, and sample-opportunity matches. Differences are recorded as issues for admin review. Logged-in users can also report a concern.

This is a rule-sensitivity check. It does not prove statistical fairness across real demographic groups or guarantee that every possible bias is absent.

**Tests:** `tests/test_sprint6.py` contains `TestUS16Access`, `TestUS17Privacy`, `TestUS18Supporting`, and `TestUS19Fairness`. Sprint 7 adds administrative and review edge cases.

## Sprint 7 - System Quality and Maintainability

**Goal:** Keep the frontend understandable and check that existing behavior survives changes.

**Story:** US-20 - Keep Core Components Maintainable.

**Requirement:** NFR-10.

Current frontend support includes:

- A separate parser module and fairness module.
- Shared Jinja2 layout, navigation, role tabs, and responsible-use / concern-reporting partials.
- Reusable authentication and permission decorators.
- Central helpers for scoring, skill comparison, file deletion, access logging, and retention.
- Consistent 400, 403, 404, and upload-size error handling.
- Regression tests for parser edge cases, access failures, matching, staff reviews, and admin operations.

`app.py` still combines routes, in-memory storage, scoring, and matching in one module. Further separation and backend integration remain possible improvements. This sprint does not add a separate student-facing workflow.

**Tests:** `tests/test_sprint7.py`. The separate backend also contains Sprint 7 work, but backend tests and middleware are outside the frontend test result reported here.

## Application routes

Route placeholders identify values supplied by the application.

| Method | Route | Purpose / access |
|---|---|---|
| GET | `/` | Public landing page |
| GET, POST | `/register` | Register a student |
| GET, POST | `/login` | Log in using matching credentials and role |
| GET | `/logout` | Clear the session |
| GET | `/dashboard` | Logged-in dashboard; staff/admin redirect to staff dashboard |
| POST | `/upload` | Student resume upload |
| GET | `/resume/<resume_id>` | Own successfully parsed resume |
| GET, POST | `/matching` | Student sample opportunities and JD comparison |
| GET | `/staff/dashboard` | Authorized placement summary reports |
| GET | `/staff/students` | Authorized student list |
| GET | `/staff/students/<student_email>/resumes/<resume_id>` | Authorized student analysis; logs access |
| POST | `/staff/students/<student_email>/resumes/<resume_id>/review` | Authorized human review |
| POST | `/resume/<resume_id>/delete` | Delete an owned resume |
| GET | `/my-data.json` | Logged-in personal-data JSON export |
| GET | `/privacy` | Public privacy and analysis-method notice |
| POST | `/fairness/report` | Logged-in fairness concern |
| GET | `/admin/access` | Admin access-management page |
| POST | `/admin/access/<email>` | Admin update of an existing account |
| GET | `/admin/fairness` | Admin fairness factors, results, and issues |
| POST | `/admin/fairness/run` | Run the fairness check |
| POST | `/admin/fairness/<issue_id>/resolve` | Record review of a fairness issue |
| GET | `/admin/data` | Admin retention information and logs |
| POST | `/admin/data/purge` | Admin cleanup of expired uploads |

## Testing

### Run the full frontend suite

From the **repository root**, with the virtual environment activated:

```bash
python -m pytest -c frontend/pytest.ini frontend/tests -v
```

Run the full suite from the repository root because a Sprint 7 test reads `frontend/sample_resumes/sample_resume.pdf` relative to the working directory. Running the full suite directly inside `frontend/` can make that fixture path fail.

To run one file from the repository root:

```bash
python -m pytest -c frontend/pytest.ini frontend/tests/test_sprint1.py -v
python -m pytest -c frontend/pytest.ini frontend/tests/test_sprint6.py -v
python -m pytest -c frontend/pytest.ini frontend/tests/test_sprint7.py -v
```

### Verified result

On **3 December 2026**, the frontend suite was run in an isolated copy using Python 3.13 and the repository-root command:

```text
114 passed, 1 warning
```

The warning was a third-party pytest-plugin deprecation warning. This result covers the existing frontend suite only; it is not a backend, browser automation, mutation-testing, performance, or coverage result.

| Test file | Main coverage |
|---|---|
| `tests/test_sprint1.py` | Login, registration, uploads, parsing, and invalid-file handling |
| `tests/test_sprint6.py` | Role permissions, sessions, CSRF, privacy, reviews, and fairness |
| `tests/test_sprint7.py` | Missing records, parser edge cases, matching, reviews, and admin regressions |

`tests/conftest.py` creates a test student and resets security-related stores. It disables CSRF by default for direct form submissions; specific Sprint 6 tests enable it when checking CSRF behavior.

There are no dedicated frontend test files for Sprints 2-5. Some of their behavior is exercised by other sprint tests, but additional targeted tests are needed before claiming complete story coverage.

### Optional coverage measurement

Coverage requires the additional `pytest-cov` package:

```bash
python -m pip install pytest-cov
python -m pytest -c frontend/pytest.ini frontend/tests --cov=app --cov=resume_parser --cov=fairness --cov-report=term-missing --cov-report=html
```

Inspect the generated report before stating a coverage percentage. No 100% code-coverage claim is made here.

### Sample files

| Sample | Purpose / expected behavior |
|---|---|
| `sample_resume.pdf` | Readable PDF for successful processing |
| `sample_resume.docx` | Readable DOCX for successful processing |
| `scanned_resume.pdf` | Image-only document; no usable text |
| `fake_resume.pdf` | Invalid file signature |
| `protected_resume.pdf` | Password-protected PDF |

Keep these fixtures available for tests and demonstrations.

## Configuration

| Setting | Default | How it is controlled |
|---|---|---|
| `SECRET_KEY` | Development fallback in source | `SECRET_KEY` environment variable |
| `SESSION_COOKIE_SECURE` | Disabled | Set `HTTPS=1` when serving through HTTPS |
| `RETENTION_DAYS` | `365` | `RETENTION_DAYS` environment variable |
| `UPLOAD_FOLDER` | `frontend/uploads/` | Flask configuration in `app.py` |
| File validation limit | 5 MiB | `MAX_FILE_SIZE` in `resume_parser.py` |
| Request body limit | File limit + 512 KiB | `MAX_CONTENT_LENGTH` in `app.py` |
| Idle timeout | 30 minutes | `IDLE_TIMEOUT` in `app.py` |
| Remembered-session lifetime | 7 days | `PERMANENT_SESSION_LIFETIME` in `app.py` |
| Login failure limit/window | 5 failures / 10 minutes | `LOGIN_LIMIT`, `LOGIN_WINDOW` |

Environment variables are read from the process environment; this frontend does not load a `.env` file automatically. The `HTTPS` flag controls the cookie setting and does not configure a TLS server.

For example, from `frontend/` on macOS/Linux:

```bash
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export RETENTION_DAYS=365
python app.py
```

Use a stable configured secret when session continuity is required. The generated example creates a new secret whenever that export command is rerun.

## UI and accessibility

The interface uses shared cards, forms, navigation, responsive layouts, and a glass-style visual treatment.

- `style.css` supplies application layout and components.
- `landing.css` styles the public landing page.
- `liquid.css` supplies glass effects and preference-based adjustments.
- `main.js` handles interactions such as password visibility, form helpers, and decorative motion.
- Shared templates provide navigation, role selection, advisory notices, and concern forms.
- The source includes semantic labels, ARIA attributes, and reduced-motion, reduced-transparency, and increased-contrast styles.

These implementation features do not establish a completed accessibility audit, a WCAG conformance level, or a measured frame-rate guarantee. Browser and keyboard testing should be recorded separately.

## Demonstration walkthrough

1. Start the frontend and open the landing page.
2. Register a student and log in using the Student tab.
3. Upload a scanned or invalid sample to demonstrate a clear error and retry.
4. Give consent and upload `sample_resumes/sample_resume.pdf`.
5. Show parsed contact details, sections, skill groups, checklist explanations, and the score.
6. Point out that advanced insight cards remain pending in this frontend.
7. Open **Matching**, choose the resume, and paste a job description containing recognizable skills such as Python, SQL, and Flask.
8. Show matched/missing skills and the ranked sample opportunities.
9. Log out; log in as the placement officer and open the staff dashboard and student analysis.
10. Save a human review with an optional note.
11. Log back in as the student to view the saved review and staff-access history; demonstrate the personal-data JSON export.
12. Log in as admin to inspect access controls, run the fairness check, review a concern, and view retention/access logs.

Use demonstration accounts and sample resumes for these steps. A fairness-check outcome should be described from the actual displayed run rather than assumed in advance.

## Known limitations and remaining work

- **In-memory application records:** Registration, metadata, reviews, and logs do not survive a process restart. Uploaded files can remain on disk without their in-memory records.
- **Separate backend:** PostgreSQL persistence and richer backend NLP are not connected to this Flask application.
- **Partial Sprint 3 integration:** Advanced scoring, formatting, content-quality, and prioritized-improvement cards show pending states.
- **Keyword-based analysis:** Skills outside the configured vocabulary or phrased differently can be missed. Checklist scores do not measure overall resume quality.
- **Document layout limits:** Scanned documents are not handled with OCR; parsing is based on readable text and recognized headings.
- **Sample opportunity data:** There is no live job feed, application submission, or placement-portal integration.
- **Limited reports/export:** Staff reports are on-screen; personal-data export is JSON, not a downloadable resume-analysis PDF.
- **Review storage:** Only the current review per resume is retained by the frontend.
- **Incomplete verification:** Dedicated Sprint 2-5 tests, measured coverage, browser/GUI testing, mutation testing, performance testing, and broader fairness evaluation require separate evidence.
- **Development setup:** Debug mode, seeded accounts, and the development secret need deployment-specific changes. This directory does not provide a production deployment configuration.

## Troubleshooting

| Problem | What to check |
|---|---|
| `ModuleNotFoundError` | Activate the environment and install `frontend/requirements.txt` using the same Python interpreter |
| Port 5000 already in use | Stop the other Flask process, or run `python -m flask --app app run --port 5001` from `frontend/` |
| Correct password rejected | Check the selected role tab, account status, and recent failed attempts |
| Upload requests fail | Confirm first-upload consent, supported format, file size, readable text, and that the file is not encrypted |
| Resume sections or skills are missing | Use clear headings and recognize the parser's heading/keyword limits |
| Form expired / CSRF error | Reload the page and submit the newly rendered form |
| Account or analysis disappears after restart | Application records are currently held in memory |
| Advanced insights remain pending | Those cards are not yet connected to backend results |
| A Sprint 7 test cannot find its sample PDF | Run the frontend suite from the repository root with the command above |

For project-wide scope and requirement traceability, see [the root README](../README.md), [Epics.md](../Epics.md), and [User_Stories.md](../User_Stories.md).

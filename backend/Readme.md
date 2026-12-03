# Resume Analyzer for College Placements — Backend

## Overview
The backend powers resume processing, placement readiness evaluation, job-description matching, staff review workflows, privacy protection, and ethical decision governance for college placements. It is built with a modular, decoupled architecture supporting students, placement officers, career counselors, and administrators.

---

## Sprint Coverage (Sprints 1–7)

* **Sprint 1 — Foundation & Secure Upload (US-01 to US-04)**
  JWT authentication, user registration/login, file validation (type & size), resume upload, disk storage, and raw text extraction from PDF/DOCX files.
* **Sprint 2 — Information Extraction & Placement Readiness (US-05 to US-07)**
  Skill extraction with taxonomy and alias normalization, resume section segmentation, normalized PostgreSQL persistence, and 6-criteria placement readiness evaluation.
* **Sprint 3 — Weak Areas, STAR Suggestions & JD Comparison (US-08 to US-11)**
  Prioritized improvement detection (High/Medium/Low), STAR-based bullet auditing and suggestions, plain-English score deduction explanations, and Job Description (JD) parsing & skill-gap matching.
* **Sprint 4 — Opportunity Matching, Staff Portal & Dashboard (US-12 to US-15)**
  Relevance-ranked campus opportunities showing required vs. preferred missing skills, placement officer resume inspection with access logging, counselor reviews, and batch-level analytics dashboards.
* **Sprint 5 — RBAC Management, PII Privacy & Data Retention (US-16 & US-17)**
  Admin role-based access control (`student`, `placement_officer`, `career_counselor`, `admin`) with audit logging, PII masking/anonymization, institutional retention rules, and secure resume erasure (DB + physical file removal).
* **Sprint 6 — Human Governance & Algorithmic Fairness (US-18 & US-19)**
  Human-in-the-loop decision state machine ensuring automated scores remain advisory (zero autonomous rejections, mandatory written officer rationale), plus fairness factor review and demographic neutrality checks.
* **Sprint 7 — Architecture Decoupling, Telemetry & Pilot Evaluation (US-20)**
  Decoupled parsing service and typed error boundaries, upload safeguard & timing middleware, staged `ResumePipelineOrchestrator`, repository pattern persistence, `/health` liveness/readiness/telemetry endpoints, and a 20-resume multi-domain pilot benchmark.

---

## Technology Stack
* **Language & Framework:** Python, FastAPI, Pydantic
* **Database:** PostgreSQL
* **Testing:** `pytest`, `unittest`
* **Version Control:** Git & GitHub

---

## Key API Modules
* **`/auth`** — User registration, login, JWT token generation, and current-user profile.
* **`/resumes`** — Resume upload, direct/saved parsing, skill extraction, improvement areas, STAR suggestions, JD comparison, anonymized view, and secure deletion.
* **`/opportunities`** — Ranked job/internship recommendations and required vs. preferred skill-gap breakdown.
* **`/officer` & `/dashboard`** — Student resume inspection, counselor reviews, and batch placement analytics.
* **`/admin`** — Role management, retention status, and access/audit logs.
* **`/governance` & `/fairness`** — Human decision state transitions (with advisory metadata) and algorithmic fairness audits.
* **`/health`** — Operational liveness (`/health/live`), readiness (`/health/ready`), and telemetry (`/health/telemetry`) probes.

---

## Setup
1. Install Python and the project dependencies listed in the backend configuration.
2. Configure the required environment variables (PostgreSQL connection details and JWT settings).
3. Start the FastAPI backend via `main.py` (using your configured ASGI server).
4. Open `/docs` on the local server to explore interactive Swagger API documentation.

---

## Testing
Run the backend test suite using `pytest` (or `python -m unittest` for standalone suites):
```bash
pytest
```

---

## Security & Privacy
* Enforce JWT authentication, role-based access control (RBAC), and strict resume ownership checks.
* Validate uploaded file extensions, MIME types, and size limits before processing.
* Protect student PII through masking/anonymization, retention expiry policies, and audit logs.
* Never commit `.env` files, credentials, API secrets, or private student resumes.

---

## Development Workflow
Create or switch to your feature branch, implement and test changes locally, and open a Pull Request (PR) into the target branch (`backend` or `main`).

# Resume Analyser for College Placements

**IT314 – Software Engineering | Autumn 2026–27**

**Dhirubhai Ambani University (DAU), Gandhinagar**

**Course Instructor:** Prof. Saurabh Tiwari  
**Project Mentor:** Dhruvil Mehta  
**Group:** 26  
**Academic Year:** 2026–27

**Upload it, understand it, improve it, get placed!**

---

## 1. Project Overview

**Resume Analyser for College Placements** is a web-based application designed to help students prepare more effectively for campus placements and internships.

The application provides resume uploading, document parsing, skill extraction, resume analysis, scoring, improvement recommendations, and job-description matching. It aims to make resume evaluation more structured, transparent, and accessible.

Students can identify their strengths, discover missing skills, and understand how their resumes align with different placement opportunities.

The project also includes role-based functionality for placement officers, career counsellors, and administrators, supporting placement-related analysis and responsible access to student information.

This project was developed as part of **IT314: Software Engineering**, following software engineering principles including requirements analysis, sprint planning, UML design, modular development, testing, version control, and team collaboration.

### Project Objectives

- Automate resume parsing and information extraction.
- Identify relevant technical skills, qualifications, projects, and experience.
- Evaluate resumes using defined analysis and scoring criteria.
- Generate actionable feedback and improvement suggestions.
- Compare resumes against job and internship requirements.
- Support authorized placement staff through dashboards and reports.
- Provide role-based access and privacy-oriented functionality.
- Maintain a modular architecture for testing and future improvements.

Automated results are intended to support placement preparation, not replace human judgment or determine final recruitment decisions.

---

## 2. Team Members

| Name | Student ID | Team Role |
|---|---|---|
| Nakum Tanvi Dhiren | 202401262 | Team Leader, Frontend |
| Sujal Balva | 202401216 | Database |
| Tanishk Dhawan | 202401224 | NLP |
| Topaliya Shlok Ashokbhai | 202401229 | Backend |
| Trivedi Atharv | 202401230 | NLP |
| Vamja Krish Pravinbhai | 202401239 | Database |
| Solanki Taniskumar Mehulbhai | 202401264 | Backend |
| Tejot Harshil Rajendrabhai | 202401265 | Frontend |
| Krish Hitendrakumar Paghadar | 202401429 | Frontend |
| Prerak Patel | 202401452 | Backend |

### Team Responsibilities

**Frontend Team**
- User interface design and implementation
- Authentication and registration screens
- Resume upload and analysis views
- Job-matching interface
- Student and staff dashboards
- Role-based navigation
- Frontend testing and debugging

**Backend Team**
- REST API development
- Authentication and authorization services
- Resume-processing endpoints
- Business logic and service integration
- Backend unit and integration testing
- API validation and error handling

**Database Team**
- Database schema design
- Entity relationships and data modeling
- PostgreSQL configuration
- Database integration
- User, resume, and analysis data persistence
- Database testing and validation

**NLP Team**
- Resume text extraction and processing
- Skill and keyword identification
- Resume-content analysis
- Information extraction and normalization
- Matching and scoring support
- NLP testing and evaluation

Detailed individual contributions are documented in the project's contribution records.

---

## 3. Problem Statement

Campus placement preparation requires students to present their academic achievements, technical skills, projects, and experience effectively.

However, many students face difficulties in:

- Evaluating the quality and completeness of their resumes.
- Identifying missing or underrepresented technical skills.
- Understanding the requirements of different job roles.
- Comparing their profiles with internship and placement opportunities.
- Receiving specific recommendations for resume improvement.
- Understanding how resume structure and content affect evaluation.

Manual resume evaluation can also be time-consuming for placement officers and career counsellors, particularly when working with many students.

The project addresses these challenges through a centralized platform for automated resume analysis, job-requirement comparison, and structured feedback.

---

## 4. Proposed Solution

The Resume Analyser provides a workflow in which students upload their resumes, receive an automated analysis, and use the results to improve their placement readiness.

The major processing stages are:

1. User authentication
2. Resume upload and validation
3. Resume text extraction
4. Information and skill extraction
5. Resume analysis and scoring
6. Feedback and improvement suggestions
7. Job-description matching
8. Results presentation and further improvement

The system also provides relevant features for placement staff and administrators through role-based interfaces.

---

## 5. Key Features

### 5.1 User Registration and Authentication

- Student registration and login interfaces
- Password hashing and verification
- Role-based user access
- Login error handling
- Account-status validation
- Authentication and authorization controls

The repository includes Flask session-based authentication and a separate FastAPI JWT-based authentication implementation.

The FastAPI authentication API is designed to use PostgreSQL for user records and role assignments.

### 5.2 Resume Upload and Validation

- Upload PDF and DOCX resumes
- File-extension and file-size validation
- Handling of unsupported documents
- Error reporting for invalid or unreadable files
- Resume submission through a student dashboard

The student-facing interface specifies a maximum upload size of 5 MB.

### 5.3 Resume Parsing

The parsing component processes uploaded resumes and extracts available information, including:

- Education
- Technical skills
- Projects
- Work experience
- Qualifications
- Other relevant resume content

Extraction quality depends on the resume's format, readability, and document structure.

### 5.4 Skill Extraction

The application identifies skills and relevant keywords from resume content.

The extraction process supports subsequent scoring, feedback generation, and job matching.

### 5.5 Resume Analysis and Scoring

Resume analysis evaluates the available content using defined criteria and produces structured feedback.

Analysis can consider:

- Resume completeness
- Relevant skills
- Project information
- Education and experience
- Formatting and presentation considerations
- Alignment with job requirements

Scores are intended as guidance rather than definitive assessments of a student's ability.

### 5.6 Improvement Suggestions

The application generates feedback to help students recognize areas that may need improvement.

Examples include:

- Adding missing relevant skills
- Describing projects more clearly
- Improving section organization
- Including useful technical details
- Addressing gaps between resume content and job requirements

### 5.7 Job and Internship Matching

The matching component compares extracted resume information with the requirements of available job or internship opportunities.

It supports:

- Skill comparison
- Matching-skill identification
- Missing-skill identification
- Job relevance assessment
- Match-percentage presentation
- Opportunity recommendations based on available information

### 5.8 Student Dashboard

The student dashboard provides access to:

- Resume uploads
- Resume analysis
- Extracted information
- Matching opportunities
- Feedback and suggestions
- Relevant resume-processing results

### 5.9 Placement Staff Dashboard

Authorized placement staff can access functionality intended for:

- Viewing student resume analyses
- Reviewing placement-related information
- Accessing relevant reports
- Supporting student placement preparation

Access is subject to the permissions defined for each role.

### 5.10 Administration and Responsible Use

The project includes modules related to:

- Role-based access control
- User account management
- Privacy controls
- Audit information
- Responsible use of automated scoring
- Fairness-related checks
- Access restrictions for sensitive student information

---

## 6. System Architecture

The intended system architecture separates the user interface, backend services, processing modules, and database.

```mermaid
flowchart TD
    U[Student / Placement Staff / Administrator]
    U --> FE[Frontend Interface]
    FE --> API[Backend API]
    API --> AUTH[Authentication and Authorization]
    API --> RV[Resume Validation]
    RV --> RP[Resume Parsing]
    RP --> NLP[Information and Skill Extraction]
    NLP --> SCORE[Resume Analysis and Scoring]
    NLP --> MATCH[Job Matching Engine]
    SCORE --> RESULT[Feedback and Suggestions]
    MATCH --> RESULT
    RESULT --> API
    API <--> DB[(PostgreSQL Database)]
    API --> SEC[Privacy and Access Controls]
```

### Architecture Components

| Component | Responsibility |
|---|---|
| Frontend | Displays pages, forms, dashboards, and analysis results |
| Backend API | Processes requests and coordinates application services |
| Authentication | Handles login, identity verification, and authorization |
| Resume Validator | Checks uploaded files |
| Resume Parser | Extracts readable information from resumes |
| NLP Module | Processes text and identifies relevant attributes |
| Scoring Engine | Calculates resume-analysis scores |
| Matching Engine | Compares resumes with opportunity requirements |
| Database | Stores structured application information |
| Access Control | Enforces user permissions and privacy rules |

### Deployment Architecture

The intended hosted architecture is:

```mermaid
flowchart LR
    B[User Browser] --> V[Vercel Frontend]
    V --> R[Render Backend]
    R --> S[(Supabase PostgreSQL)]
```

**Deployment integration note:** The repository also contains a Flask/Jinja application alongside the React and FastAPI components. The Flask and FastAPI authentication systems are separate implementations. End-to-end integration between the deployed frontend, FastAPI API, and PostgreSQL database must be verified before treating this architecture as fully operational.

---

## 7. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | HTML, CSS, JavaScript, Jinja2 | Server-rendered application interface |
| React Frontend | React, Vite | Separate frontend client |
| Application Server | Python, Flask | Server-rendered routes and application workflows |
| Backend API | Python, FastAPI | REST endpoints and backend services |
| Data Validation | Pydantic | API request validation |
| Database | PostgreSQL | Relational data storage |
| Database Hosting | Supabase | Hosted PostgreSQL database |
| Database Driver | Psycopg | PostgreSQL connectivity |
| Authentication | Werkzeug password hashing, JWT | Authentication implementations |
| Resume Processing | Python-based resume parsing modules | Extract resume information |
| NLP | Python NLP and text-processing modules | Text and skill analysis |
| Testing | PyTest | Automated testing |
| Version Control | Git, GitHub | Source control and collaboration |
| Frontend Hosting | Vercel | Frontend deployment |
| Backend Hosting | Render | Backend deployment |

The repository includes different frontend and backend implementations developed during the project. The precise production configuration should be checked against the active deployments.

---

## 8. Repository Structure

The main repository contains the following application components:

```text
Resume-Analyzer-for-College-Placements/
│
├── frontend/
│   ├── app.py
│   ├── database.py
│   ├── requirements.txt
│   ├── templates/
│   ├── static/
│   └── tests/
│
├── backend/
│   ├── main.py
│   ├── vercel_entry.py
│   ├── requirements.txt
│   ├── app/
│   │   ├── core/
│   │   ├── routers/
│   │   ├── services/
│   │   └── database.py
│   ├── scripts/
│   └── tests/
│
├── client/
│   └── React/Vite frontend source
│
├── documents/
│   └── Project documentation
│
├── vercel.json
└── README.md
```

This is a high-level overview. Additional source files, test suites, and documentation may be present in the repository.

### Important Modules

**`frontend/app.py`**

Contains the Flask application, server-rendered pages, student workflows, and related functionality.

**`frontend/database.py`**

Contains PostgreSQL database access functions for user records and role management.

**`backend/main.py`**

Creates the FastAPI application and registers its routers and middleware.

**`backend/app/routers/auth.py`**

Provides registration, login, and authenticated-user endpoints.

**`backend/app/routers/resumes.py`**

Contains resume-related API routes.

**`backend/app/routers/dashboard.py`**

Contains dashboard-related API routes.

**`backend/app/routers/opportunities.py`**

Contains opportunity-related API routes.

**`backend/app/routers/admin.py`**

Contains administrative API routes.

---

## 9. Installation and Local Setup

### 9.1 Prerequisites

Install the following before running the project:

- Python 3
- Node.js and npm, for the React frontend
- Git
- PostgreSQL access or a configured Supabase PostgreSQL database
- A code editor such as Visual Studio Code

### 9.2 Clone the Repository

```bash
git clone https://github.com/Tanvii13/Resume-Analyzer-for-College-Placements.git

cd Resume-Analyzer-for-College-Placements
```

### 9.3 Backend Setup — FastAPI

Open a terminal in the backend directory:

```bash
cd backend
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

On macOS or Linux:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the required backend environment variables, including database connectivity and authentication settings. Refer to the backend's environment example and configuration modules for the complete required variable names.

Start the FastAPI application:

```bash
uvicorn main:app --reload
```

The default development address is:

```text
http://127.0.0.1:8000
```

Interactive API documentation is available at:

```text
http://127.0.0.1:8000/docs
```

### 9.4 Flask Application Setup

Open a separate terminal in the frontend directory:

```bash
cd frontend
```

Create and activate a Python virtual environment if necessary.

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the application's required environment variables.

Start Flask:

```bash
python app.py
```

Alternatively, use Flask's CLI:

```bash
flask --app app run
```

Use the local address printed in the terminal.

**Note:** The Flask application is a separate server-rendered implementation. Starting Flask and FastAPI independently does not automatically integrate their authentication systems.

### 9.5 React/Vite Frontend Setup

Navigate to the React client directory:

```bash
cd client
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Vite typically provides a local address such as:

```text
http://localhost:5173
```

To create a production build:

```bash
npm run build
```

The frontend API configuration must point to the correct backend URL. API integration and CORS settings should be verified in the deployed environment.

---

## 10. Database Configuration

The application uses PostgreSQL through database access functions.

Supabase provides the hosted PostgreSQL database.

### Database Entities

The repository's database integration includes tables for:

- Users
- Roles
- User-role assignments
- Resume-related records
- Other application and analysis data

### Authentication Tables

**`users`**

Stores user account information such as:

- User identifier
- Full name
- Email
- Password hash
- Account status

**`roles`**

Defines available user roles, including:

- Student
- Placement Officer
- Career Counselor
- Administrator

**`user_roles`**

Associates users with their assigned roles.

### Database Connection

The Python database integration reads a PostgreSQL connection URI through the `DATABASE_URL` environment variable.

Example variable name:

```env
DATABASE_URL=<your-postgresql-connection-uri>
```

Do not commit actual database credentials to GitHub.

### Security Considerations

- Store passwords as hashes, not plaintext.
- Keep database credentials in environment variables.
- Use encrypted database connections.
- Restrict sensitive API operations to authorized users.
- Validate uploaded files.
- Avoid exposing secret tokens in frontend source code.

---

## 11. Authentication and API Endpoints

The FastAPI implementation includes authentication routes.

### Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` | Register a student |
| POST | `/auth/login` | Authenticate a user and issue an access token |
| GET | `/auth/me` | Retrieve the authenticated user's information |

### Registration

**Endpoint:**

```http
POST /auth/register
```

Example request:

```json
{
  "full_name": "Example Student",
  "email": "student@example.com",
  "password": "ExamplePassword123"
}
```

The API hashes the password and inserts the user into PostgreSQL along with the student role.

### Login

**Endpoint:**

```http
POST /auth/login
```

The endpoint accepts OAuth2 password-form data, using the email as the username.

On successful authentication, it returns an access token.

### Authenticated User

**Endpoint:**

```http
GET /auth/me
```

The request requires a valid bearer token.

### Other API Modules

The FastAPI application registers routers for:

- Resume management
- Health checks
- Resume insights
- Placement officer operations
- Administration
- Audit information
- Dashboard functionality
- Opportunities
- Governance
- Fairness functionality, when available

For the full list of route paths, request schemas, and responses, refer to the FastAPI Swagger interface at `/docs` while the API server is running.

---

## 12. Application Workflow

```mermaid
flowchart TD
    A([Start]) --> B[Register or Log In]
    B --> C[Open Student Dashboard]
    C --> D[Upload Resume]
    D --> E{File Valid?}
    E -- No --> F[Display Validation Error]
    F --> D
    E -- Yes --> G[Parse Resume]
    G --> H{Extraction Successful?}
    H -- No --> I[Display Extraction Issue]
    I --> D
    H -- Yes --> J[Extract Skills and Information]
    J --> K[Analyse and Score Resume]
    K --> L[Generate Feedback]
    L --> M[Compare with Job Requirements]
    M --> N[Display Matching and Missing Skills]
    N --> O{Improve Resume?}
    O -- Yes --> P[Update Resume]
    P --> D
    O -- No --> Q([End])
```

### Main Workflow

**Upload → Extract → Analyse → Explain → Match → Improve**

The process is designed to be iterative so students can improve their resumes and evaluate them again.

---

## 13. Software Engineering Methodology

The project was developed over seven sprints, covering 20 user stories.

### Sprint-wise Development

| Sprint | User Stories | Primary Focus |
|---|---|---|
| Sprint 1 | US-01 to US-04 | Registration, login, resume upload, parsing, invalid-file handling |
| Sprint 2 | US-05 to US-07 | Skill extraction, placement analysis, overall score |
| Sprint 3 | US-08 to US-10 | Improvement areas, suggestions, score explanations |
| Sprint 4 | US-11 to US-13 | Job-description comparison, opportunity matching, matching and missing skills |
| Sprint 5 | US-14 to US-15 | Staff resume-analysis access, placement dashboards and reports |
| Sprint 6 | US-16 to US-19 | Role-based access, privacy, responsible use, fairness checks |
| Sprint 7 | US-20 | Modular components, integration, and maintainable processing pipeline |

### Software Engineering Activities

Throughout development, the team worked on:

- Requirements elicitation
- Functional and non-functional requirements
- User stories and acceptance criteria
- Sprint planning
- UML diagrams
- System design
- Object design
- Modular implementation
- Version control
- Code review
- Testing and debugging
- Deployment and documentation

---

## 14. Software Design Documentation

The project documentation covers:

### Requirements

- Software Requirements Specification
- Functional requirements
- Non-functional requirements
- User stories
- Acceptance criteria

### Design

- Use case diagrams
- Class diagrams
- Sequence diagrams
- Activity diagrams
- State diagrams, where applicable
- Combined system design
- Object design

### Implementation

- Application source code
- API modules
- Database integration
- Processing modules
- Frontend implementation

### Testing

- Unit tests
- White-box tests
- System tests
- Black-box tests
- Acceptance tests
- GUI tests
- Regression tests
- Mutation tests
- Non-functional tests

Relevant reports and design artefacts are included in the project's documentation and submission materials.

---

## 15. Testing and Quality Assurance

Testing was performed across the frontend, backend, database, and NLP components.

### 15.1 Unit Testing

Unit tests evaluate individual functions and components, including validation, processing, authentication, and supporting utilities.

The project uses Python's **PyTest** framework for automated tests.

Example commands:

```bash
cd backend
python -m pytest tests
```

For frontend Python tests:

```bash
cd frontend
python -m pytest tests
```

### 15.2 White-Box Testing

White-box testing examines internal program logic and control paths.

Testing considerations include:

- Conditional branches
- Input validation
- Exception handling
- Authentication logic
- Processing functions
- Boundary conditions

### 15.3 Black-Box Testing

Black-box testing evaluates observable behavior without relying on implementation details.

Examples include:

- Valid and invalid registration
- Correct and incorrect login credentials
- Unsupported resume uploads
- Invalid document handling
- Resume analysis behavior
- Job-matching functionality
- Access restrictions

### 15.4 System and Acceptance Testing

System testing evaluates integrated workflows and checks whether application behavior meets the specified user stories and acceptance criteria.

### 15.5 GUI Testing

GUI testing covers:

- Navigation
- Forms and validation messages
- Registration and login screens
- Upload interfaces
- Dashboards
- Analysis results
- Feedback presentation
- Responsive layouts

### 15.6 Mutation Testing

Mutation testing assesses whether test cases detect intentionally introduced changes in application logic.

### 15.7 Non-Functional Testing

Non-functional testing considers:

- Performance
- Reliability
- Security
- Maintainability
- Usability
- Robustness
- Error handling

### 15.8 Coverage

Code coverage should be reported using the actual coverage reports for each tested module.

For example:

```bash
python -m pytest --cov=app --cov-report=term-missing
```

The appropriate coverage target depends on the package structure.

Coverage claims should refer to the exact test run and module scope. Unit test success does not, by itself, establish full end-to-end integration.

---

## 16. Deployment

The project includes configurations and components for cloud deployment.

### Frontend Hosting

**Vercel**

Production frontend:

https://resume-analyzer-for-college-placeme.vercel.app

### Backend Hosting

**Render**

Backend service:

https://resume-analyzer-backend-3smy.onrender.com

### Database Hosting

**Supabase PostgreSQL**

Used as the intended persistent database for users and application data.

### Deployment Verification

The deployment should be checked against the following workflow:

1. Open the deployed frontend.
2. Register a new student.
3. Confirm the student is created in PostgreSQL.
4. Log in using the registered credentials.
5. Confirm authenticated dashboard access.
6. Upload a valid resume.
7. Confirm successful parsing and analysis.
8. Verify job-matching results.
9. Verify persistent records where required.
10. Log out and log in again.
11. Verify that unauthorized users cannot access protected resources.

**Known integration limitation:** During deployment verification, Flask registration was found to use an in-memory `USERS` dictionary. The FastAPI implementation contains PostgreSQL-backed authentication endpoints, but the live frontend-to-FastAPI integration and persistence behavior require confirmation. A successful dashboard login alone does not establish database persistence.

---

## 17. Security, Privacy, and Responsible Use

Since resumes contain personal information, security and responsible data handling are important considerations.

### Security Measures

The project includes or is designed to support:

- Password hashing
- Authentication
- Role-based authorization
- Account-status checks
- File-upload validation
- Protected endpoints
- Access-control checks
- Controlled database access
- Handling of invalid or unauthorized requests

### Privacy Considerations

- Student resume information should only be accessible to authorized users.
- Sensitive credentials must not be committed to the repository.
- Resume information should be processed only for intended purposes.
- Student analysis must be protected according to role permissions.
- Deployment secrets should be managed through hosting-platform environment settings.

### Responsible Analysis

Automated scoring and skill matching may not fully capture a student's capabilities.

The platform is intended to help users understand and improve resumes, rather than automatically determine candidate eligibility or placement outcomes.

Fairness and responsible-use checks form part of the project's software engineering scope.

---

## 18. Project Milestones

| Milestone | Completion Date |
|---|---|
| Project selection and problem identification | 11 September 2026 |
| Requirements gathering and SRS | 28 September 2026 |
| System design and UI wireframes | 14 October 2026 |
| Core frontend and backend development | 24 November 2026 |
| Database integration and parsing/analysis development | 2 December 2026 |
| Testing, validation, and debugging | 2 December 2026 |
| Final integration, deployment, and documentation | 3 December 2026 |

The team completed the planned development milestones and delivered project components across seven sprints.

Some deployment integration issues were identified during final validation and are documented as limitations.

---

## 19. Achievements

The project team's major achievements include:

- Development of a resume upload and parsing workflow.
- Implementation of skill extraction and resume-analysis components.
- Resume scoring and improvement feedback.
- Job-requirement and opportunity-matching functionality.
- Student and placement staff interfaces.
- Role-based application functionality.
- Privacy and fairness-related modules.
- Separate backend API modules.
- PostgreSQL database integration code.
- Automated tests across different application components.
- Completion of seven development sprints covering 20 user stories.
- Collaboration among ten team members.

The project also provided practical experience in integrating independently developed modules and deploying a multi-component web application.

---

## 20. Challenges and Lessons Learnt

### 20.1 Integration Challenges

Separately developed frontend, backend, NLP, and database modules introduced interface mismatches and integration difficulties.

**Lesson:** Agree on API contracts and component interfaces early.

### 20.2 Deployment Challenges

Deployment required coordinating application startup commands, environment variables, authentication flows, database connectivity, and cross-origin requests.

**Lesson:** Begin deployment early and verify functionality throughout development.

### 20.3 Database Integration

Database schemas and application logic must remain consistent.

**Lesson:** Test persistence through complete application workflows rather than only testing database connectivity.

### 20.4 Testing

Some integration issues become visible only when the entire application is exercised.

**Lesson:** Unit testing should be supplemented with system, regression, and end-to-end testing.

### 20.5 Team Coordination

Managing contributions from ten team members required consistent Git workflows, reviews, and communication.

**Lesson:** Frequent integration and clearly assigned responsibilities reduce last-minute conflicts.

---

## 21. Known Limitations and Incomplete Integrations

The following areas require particular attention during final verification:

- Complete integration of the deployed frontend with the FastAPI backend.
- Persistent registration and login through PostgreSQL.
- Cross-origin communication between frontend and backend hosts.
- Session or token handling across deployed services.
- Persistence of uploaded resumes and analysis records.
- End-to-end validation of all role-based workflows.
- Handling of unusual, scanned, or complex resume layouts.
- Performance under larger workloads.

The existence of individual modules or passing unit tests should not be treated as proof that every production workflow is fully integrated.

---

## 22. Future Scope

Potential future enhancements include:

- Improved parsing for complex resume layouts.
- OCR support for scanned resume documents.
- More advanced NLP-based skill extraction.
- Semantic resume and job-description matching.
- Resume version history and comparison.
- Role-specific resume improvement guidance.
- Personalized learning recommendations.
- Expanded placement analytics.
- Better handling of domain-specific skills.
- Additional accessibility improvements.
- Enhanced fairness testing.
- Integration with institutional placement portals, where permitted.
- Performance optimization and scalable processing.
- Improved monitoring and error reporting.
- More comprehensive end-to-end testing.

---

## 23. Project Demonstration

The project demonstration is intended to cover:

1. Project introduction and objectives
2. Registration and authentication
3. Student dashboard
4. Resume upload
5. Resume parsing
6. Analysis and scoring
7. Improvement suggestions
8. Job matching
9. Placement staff features
10. Administrative and privacy controls
11. GitHub repository structure and development workflow

**Live Application:** https://resume-analyzer-for-college-placeme.vercel.app

**GitHub Repository:** https://github.com/Tanvii13/Resume-Analyzer-for-College-Placements

**Demo Video:** https://youtu.be/Wu3BUEOUD8M

---

## 24. Project Documentation

The final project documentation is organized around the IT314 submission requirements, including:

- SRS and requirements
- User stories and use cases
- Sprint deliverables
- Combined system design
- Class and sequence diagrams
- Object design
- Testing reports
- Source code
- Known limitations
- Team contributions
- Presentation slides
- Additional supporting artifacts

These materials provide evidence of the team's software development process and project outcomes.

---

## 25. Repository and Version Control

**GitHub Repository:**

https://github.com/Tanvii13/Resume-Analyzer-for-College-Placements

Git and GitHub were used for:

- Parallel development
- Feature branches
- Commits and pull requests
- Code review
- Change tracking
- Integration
- Team collaboration

The `main` branch contains the integrated repository version used for deployment and submission activities.

---

## 26. Acknowledgements

We express our gratitude to **Prof. Saurabh Tiwari**, Course Instructor for IT314: Software Engineering, for providing guidance on software engineering principles, project development, and evaluation.

We also thank **Dhruvil Mehta**, Project Mentor, for supporting the team throughout the development process.

We acknowledge the contributions of every team member involved in requirements analysis, design, implementation, testing, integration, deployment, and documentation.

---

## 27. Conclusion

The **Resume Analyser for College Placements** project demonstrates the application of software engineering practices to a practical student-placement problem.

Through resume processing, skill extraction, scoring, job matching, and role-based application functionality, the system aims to help students understand and improve their resumes.

The project also provided experience in requirements engineering, iterative development, UML design, collaborative programming, testing, backend integration, database management, and deployment.

The resulting implementation provides a foundation for further improvements in resume evaluation, placement preparation, and institutional career-support systems.

---

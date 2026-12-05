from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.exceptions import register_exception_handlers
from app.core.middleware import (
    ExecutionTimingMiddleware,
    UploadSafeguardMiddleware,
)
from app.routers.auth import router as auth_router
from app.routers.resumes import router as resumes_router
from app.routers.health import router as health_router
from app.routers.admin_audit import router as admin_audit_router
from app.routers.resume_insights import router as resume_insights_router
from app.routers.officer import router as officer_router, staff_router
from app.routers.admin import router as admin_router
from app.routers.governance import router as governance_router
from app.routers.dashboard import router as dashboard_router
from app.routers.opportunities import router as opportunities_router

try:
    from app.routers.fairness import router as fairness_router
except ImportError:
    fairness_router = None

app = FastAPI(
    title="Resume Analyzer API",
    description="Backend API for the Resume Analyzer for College Placements project.",
    version="0.1.0",
)

register_exception_handlers(app)
app.add_middleware(UploadSafeguardMiddleware)
app.add_middleware(ExecutionTimingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://resume-analyzer-for-college-placeme.vercel.app",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5000",
        "http://127.0.0.1:5000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth_router)
app.include_router(resumes_router)
app.include_router(health_router)
app.include_router(admin_audit_router)
app.include_router(resume_insights_router)
app.include_router(officer_router)
app.include_router(staff_router)
app.include_router(admin_router)
app.include_router(governance_router)
app.include_router(dashboard_router)
app.include_router(opportunities_router)

if fairness_router is not None:
    app.include_router(fairness_router)


@app.get("/")
def root():
    return {"message": "Resume Analyzer API is running", "status": "success"}


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "resume-analyzer-backend"}
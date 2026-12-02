
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Core application infrastructure
from app.core.exceptions import register_exception_handlers
from app.core.middleware import (
    ExecutionTimingMiddleware,
    UploadSafeguardMiddleware,
)

# Authentication and resume routers
from app.routers.auth import router as auth_router
from app.routers.resumes import router as resumes_router

# Health and audit routers
from app.routers.health import router as health_router
from app.routers.admin_audit import router as admin_audit_router

# Resume-related routers
from app.routers.resume_insights import router as resume_insights_router
from app.routers.officer import router as officer_router

# Admin and governance routers
from app.routers.admin import router as admin_router
from app.routers.governance import router as governance_router

# Dashboard and opportunities routers
from app.routers.dashboard import router as dashboard_router
from app.routers.opportunities import router as opportunities_router


# Optional fairness router
try:
    from app.routers.fairness import router as fairness_router
except ImportError:
    fairness_router = None


# Initialize FastAPI application
app = FastAPI(
    title="Resume Analyzer API",
    description="Backend API for the Resume Analyzer for College Placements project.",
    version="0.1.0",
)


# ==================================================
# Register centralized exception handlers
# ==================================================

register_exception_handlers(app)


# ==================================================
# Register application middleware
# ==================================================

app.add_middleware(UploadSafeguardMiddleware)
app.add_middleware(ExecutionTimingMiddleware)


# ==================================================
# CORS middleware for frontend integration
# ==================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
    ],
    allow_headers=[
        "Authorization",
        "Content-Type",
    ],
)


# ==================================================
# Register API routers
# ==================================================

app.include_router(auth_router)
app.include_router(resumes_router)
app.include_router(health_router)
app.include_router(admin_audit_router)

app.include_router(resume_insights_router)
app.include_router(officer_router)

app.include_router(admin_router)
app.include_router(dashboard_router)
app.include_router(opportunities_router)
app.include_router(governance_router)


# Register optional fairness router
if fairness_router is not None:
    app.include_router(fairness_router)


# ==================================================
# Root API endpoint
# ==================================================

@app.get("/")
def root():
    return {
        "message": "Resume Analyzer API is running",
        "status": "success",
    }


# ==================================================
# Health check endpoint
# ==================================================

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "resume-analyzer-backend",
    }

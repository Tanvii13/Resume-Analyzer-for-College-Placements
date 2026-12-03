
import logging

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)

from app.repositories.opportunity_repository import (
    OpportunityRepository,
)
from app.routers.auth import UserResponse, get_current_user
from app.services.opportunity_matcher import OpportunityMatcherService
from app.services.persistence_service import get_extraction
from app.schemas.opportunity_schemas import (
    OpportunityRecommendationsResponse,
    OpportunityMatchCard,
    SingleOpportunityMatchRequest,
)

router = APIRouter(
    prefix="/opportunities",
    tags=["Opportunities & Job Matching"],
)

logger = logging.getLogger(__name__)
matcher_service = OpportunityMatcherService()


def get_student_resume_skills(current_user):
    """Get extracted skills from the student's latest resume."""
    try:
        resume_context = OpportunityRepository.get_student_resume_context(
            current_user.email
        )

        if resume_context is None:
            return []

        extraction = get_extraction(
            resume_context["resume_id"],
            resume_context["user_id"],
        )

        if not extraction:
            return []

        skills = extraction.get("skills", [])

        if not isinstance(skills, list):
            return []

        return [
            skill for skill in skills
            if isinstance(skill, str) and skill.strip()
        ]

    except Exception:
        logger.exception("Failed to retrieve student resume skills.")
        return []


def get_database_opportunities():
    """Fetch active opportunities and convert them to matcher format."""
    opportunities = OpportunityRepository.get_active_opportunities()

    return [
        {
            "id": str(opp["id"]),
            "title": opp["title"],
            "company": opp["company"] or "Not specified",
            "location": opp["location"] or "Not specified",
            "opportunity_type": (
                "Internship"
                if opp["type"] == "internship"
                else "Full-time"
            ),
            "required_skills": opp["required_skills"],
            "preferred_skills": opp["preferred_skills"],
        }
        for opp in opportunities
        if opp["required_skills"] or opp["preferred_skills"]
    ]


# ==================================================
# 1. GET RECOMMENDED OPPORTUNITIES (US-12 & US-13)
# ==================================================

@router.get(
    "/recommended",
    response_model=OpportunityRecommendationsResponse,
    status_code=status.HTTP_200_OK,
)
def get_recommended_opportunities(
    current_user: UserResponse = Depends(get_current_user),
):
    """Rank active database opportunities against resume skills."""
    try:
        resume_skills = get_student_resume_skills(current_user)

        if not resume_skills:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No extracted resume skills found. Please upload and analyze your resume first.",
            )

        opportunities_pool = get_database_opportunities()

        ranked_result = matcher_service.rank_opportunities_for_student(
            resume_skills=resume_skills,
            opportunities_pool=opportunities_pool,
            min_threshold_pct=25.0,
        )

        return OpportunityRecommendationsResponse(**ranked_result)

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to calculate recommended opportunities.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to generate opportunity recommendations.",
        ) from exc


# ==================================================
# 2. EVALUATE SINGLE OPPORTUNITY MATCH (US-13)
# ==================================================

@router.post(
    "/evaluate-match",
    response_model=OpportunityMatchCard,
    status_code=status.HTTP_200_OK,
)
def evaluate_single_match(
    payload: SingleOpportunityMatchRequest,
    current_user: UserResponse = Depends(get_current_user),
):
    """Compare resume skills against one database opportunity."""
    try:
        resume_skills = get_student_resume_skills(current_user)

        if not resume_skills:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No extracted resume skills found. Please upload and analyze your resume first.",
            )

        try:
            opportunity_id = str(payload.opportunity_id)
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid opportunity ID.",
            )

        opportunity = OpportunityRepository.get_opportunity_by_id(
            opportunity_id
        )

        if opportunity is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Opportunity not found or no longer active.",
            )

        if not opportunity["required_skills"] and not opportunity["preferred_skills"]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="This opportunity does not have any skills configured for matching.",
            )

        matcher_opportunity = {
            "id": str(opportunity["id"]),
            "title": opportunity["title"],
            "company": opportunity["company"] or "Not specified",
            "location": opportunity["location"] or "Not specified",
            "opportunity_type": (
                "Internship"
                if opportunity["type"] == "internship"
                else "Full-time"
            ),
            "required_skills": opportunity["required_skills"],
            "preferred_skills": opportunity["preferred_skills"],
        }

        card = matcher_service.evaluate_single_opportunity(
            resume_skills=resume_skills,
            opportunity=matcher_opportunity,
        )

        return OpportunityMatchCard(**card)

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to evaluate single opportunity match.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to evaluate opportunity match.",
        ) from exc

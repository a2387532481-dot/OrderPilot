from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.config import Settings, get_settings
from backend.app.core.skill_loader import SkillLoader
from backend.app.database.session import get_db
from backend.app.schemas.agent import HealthResponse


router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    db.execute(text("SELECT 1"))
    engine_mode, model_name = settings.resolve_llm_runtime()
    loaded_skills = SkillLoader(settings.skills_dir).list_skill_names(business_only=True)
    return HealthResponse(
        status="ok",
        database="connected",
        llm_mode=settings.llm_mode,
        engine_mode=engine_mode,
        model_name=model_name,
        loaded_skills=loaded_skills,
    )

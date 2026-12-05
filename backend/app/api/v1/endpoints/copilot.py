from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import AuthContext, require_roles
from app.db.session import get_db
from app.schemas.intel import CopilotAskRequest, CopilotAskResponse
from app.services.rag_service import answer_copilot_question, check_copilot_rate_limit

router = APIRouter(prefix="/copilot", tags=["AI RAG Copilot"])


@router.get("/status")
def copilot_status(
    _ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
) -> dict[str, object]:
    settings = get_settings()
    return {
        "groq_enabled": bool(settings.groq_api_key.strip()),
        "model": settings.groq_model
        if settings.groq_api_key.strip()
        else "deterministic-sql-tfidf",
        "tavily_enabled": bool(settings.tavily_api_key.strip()),
        "zero_key_tools": ["tenant_sql_db", "docs_tfidf", "open_meteo_weather", "gdelt_doc_2.0"],
    }


@router.post("/ask", response_model=CopilotAskResponse)
def ask_copilot(
    payload: CopilotAskRequest,
    ctx: AuthContext = Depends(require_roles(allow_demo_read=True)),
    db: Session = Depends(get_db),
) -> dict:
    if not check_copilot_rate_limit(ctx.user.id):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Copilot rate limit exceeded. Please wait a few seconds before asking again.",
        )

    return answer_copilot_question(
        db=db,
        organization=ctx.organization,
        question=payload.question,
        include_web_intel=payload.include_web_intel,
        include_weather=payload.include_weather,
        conversation_history=payload.conversation_history,
    )

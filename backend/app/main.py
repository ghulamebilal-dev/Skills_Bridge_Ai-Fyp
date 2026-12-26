import logging

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.sentry import init_sentry
from app.core.storage import get_storage
from app.db.session import get_db
from app.db import models_phase03, models_phase04, models_phase05, models_phase06, models_phase07, models_phase2, models_phase3, models_prod, models_v2  # noqa: F401
from app.modules.admin.router import router as admin_router
from app.modules.classroom.router import router as classroom_router
from app.modules.dashboards.router import router as dashboards_router
from app.modules.email.router import router as email_router
from app.modules.learning.router import router as learning_router
from app.modules.payments.router import router as payments_router
from app.modules.research.router import router as research_router
from app.modules.researcher.router import router as researcher_router
from app.modules.wellbeing.router import router as wellbeing_router
from app.modules.ai.router import router as ai_router
from app.modules.blueprint_api.router import router as blueprint_router
from app.modules.auth.router import router as auth_router
from app.modules.booking.router import router as booking_router
from app.modules.marketplace.router import router as marketplace_router
from app.modules.notifications.router import router as notifications_router
from app.modules.phase02.router import router as phase02_router
from app.modules.phase03.router import router as phase03_router
from app.modules.phase04.router import router as phase04_router
from app.modules.phase05.router import router as phase05_router
from app.modules.phase06.router import router as phase06_router
from app.modules.phase07.router import router as phase07_router
from app.modules.students.router import router as students_router
from app.modules.teachers.router import router as teachers_router

settings = get_settings()
logging.basicConfig(level=logging.INFO)
init_sentry(settings)
app = FastAPI(title=settings.app_name, version="2.0.0-blueprint",
              description="SkillBridge AI Phase 3 — marketplace, learning ecosystem, gamification, research, wellbeing, AI assistant/RAG/recommendations/adaptive testing/ML registry.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list,
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

api = APIRouter(prefix="/api/v1")
for r in (auth_router, teachers_router, marketplace_router, booking_router,
          admin_router, notifications_router, students_router, ai_router, blueprint_router,
          learning_router, research_router, researcher_router, wellbeing_router, classroom_router,
          payments_router, dashboards_router, phase02_router, phase03_router, phase04_router,
          phase05_router, phase06_router, phase07_router, email_router):
    api.include_router(r)


@api.get("/health", tags=["health"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    redis_status = "not_configured"
    try:
        import redis as redis_lib
        redis_lib.from_url(settings.redis_url, socket_connect_timeout=2).ping()
        redis_status = "ok"
    except Exception:
        redis_status = "unreachable"
    return {"status": "ok", "database": "ok", "redis": redis_status,
            "environment": settings.environment}


@api.get("/files/public/{key}", tags=["files"])
def public_file(key: str):
    """Only the public bucket (avatars) is served here. Private credential
    documents have no public route at all."""
    data = get_storage().read("public", key)
    media = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    ext = "." + key.rsplit(".", 1)[-1].lower() if "." in key else ""
    if ext not in media:
        raise HTTPException(404, "File not found")
    return Response(content=data, media_type=media[ext],
                    headers={"Cache-Control": "public, max-age=86400"})


app.include_router(api)


@app.get("/")
def root():
    return {"service": settings.app_name, "docs": "/docs", "health": "/api/v1/health"}

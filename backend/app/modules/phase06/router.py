"""Phase 06 LMS API aggregator (all sub-routers share prefix /lms)."""
from fastapi import APIRouter

from app.modules.phase06.courses import router as courses_router
from app.modules.phase06.dashboards import router as dashboards_router
from app.modules.phase06.live import router as live_router
from app.modules.phase06.social import router as social_router
from app.modules.phase06.work import router as work_router

router = APIRouter()
for sub in (courses_router, live_router, work_router, social_router,
            dashboards_router):
    router.include_router(sub)

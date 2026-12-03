from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.bootstrap import ensure_operator
from app.config import get_settings
from app.db import make_engine, make_session_factory
from app.routers.api import router
from app.routers.operations import router as operations_router
from app.routers.payments import router as payments_router
from app.routers.studio import router as studio_router
from app.security import set_factory


class OriginGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] in {"POST", "PATCH", "DELETE"}:
            headers = {key.decode().lower(): value.decode() for key, value in scope["headers"]}
            origin = headers.get("origin")
            if origin and origin not in get_settings().origins:
                await JSONResponse({"detail": "허용되지 않은 출처입니다."}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = app.state.sessions()
    try:
        ensure_operator(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    sessions = make_session_factory(engine)
    set_factory(sessions)
    app = FastAPI(title="TOP GUN KOREA API", lifespan=lifespan)
    app.state.engine = engine
    app.state.sessions = sessions
    app.add_middleware(OriginGuard)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    )
    app.include_router(router)
    app.include_router(operations_router)
    app.include_router(studio_router)
    app.include_router(payments_router)
    return app


app = create_app() if get_settings().database_url else FastAPI(title="TOP GUN KOREA API")

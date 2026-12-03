from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.bootstrap import ensure_operator
from app.config import get_settings
from app.db import make_engine, make_session_factory
from app.routers.api import router
from app.security import set_factory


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
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(router)
    return app


app = create_app() if get_settings().database_url else FastAPI(title="TOP GUN KOREA API")

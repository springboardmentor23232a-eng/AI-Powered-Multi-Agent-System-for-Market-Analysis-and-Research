"""App entry point. Routers in app/routers are picked up automatically, so later
milestones only add files."""
import importlib
import logging
import pkgutil
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models, routers  # noqa: F401  (models registers the tables)
from .config import settings
from .db import Base, engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
modules = [importlib.import_module(f"{routers.__name__}.{m.name}") for m in pkgutil.iter_modules(routers.__path__)]


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    for m in modules:
        if hasattr(m, "on_startup"):
            m.on_startup()
    yield


app = FastAPI(title="Multi-Agent Stock Research Analyst", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip().rstrip("/") for o in settings.cors_origins.split(",")],
                   allow_methods=["*"], allow_headers=["*"])
for m in modules:
    app.include_router(m.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "data_provider": settings.data_provider}

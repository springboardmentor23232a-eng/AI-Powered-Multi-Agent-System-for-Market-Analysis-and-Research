from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.config import settings
from app.database import Base, engine
from app.production_config import configure_production_app
from app.routers.auth_router import router as auth_router
from app.routers.workspace_router import router as workspace_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.APP_NAME, version="1.0.0", lifespan=lifespan)
configure_production_app(app)

app.include_router(auth_router)
app.include_router(workspace_router)


@app.get("/health")
def health_check():
    return {"status": "ok", "app": settings.APP_NAME}

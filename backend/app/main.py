"""FastAPI application entry point."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agents, auth, research, stocks, watchlist
from app.config import get_settings
from app.database import close_db_client, init_db_indexes

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Verify MongoDB connection and create collection indexes on startup."""
    init_db_indexes()
    yield
    close_db_client()


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Full Multi-Agent Stock Research Platform (LangGraph + FastAPI + MongoDB + React)",
    lifespan=lifespan,
)

# Allow the React (Vite) frontend to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routers
app.include_router(auth.router)
app.include_router(stocks.router)
app.include_router(watchlist.router)
app.include_router(watchlist.multi_router)
app.include_router(agents.router)
app.include_router(research.router)


@app.get("/api/health", tags=["Health"])
def health_check():
    """Simple health check endpoint to verify the API server is running."""
    return {
        "status": "ok",
        "phase": 5,
        "database": "MongoDB",
        "orchestration": "LangGraph",
        "app": settings.APP_NAME,
    }

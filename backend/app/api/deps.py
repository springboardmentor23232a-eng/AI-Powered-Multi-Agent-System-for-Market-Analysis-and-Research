"""Reusable FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import get_db, get_session_factory
from app.core.security import InvalidTokenError, decode_access_token
from app.models import User
from app.services.filings import FilingsSource, get_filings_source
from app.services.llm import LanguageModel, get_language_model
from app.services.market_data import (
    MarketDataError,
    MarketDataService,
    SymbolNotFoundError,
    get_market_data_service,
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{get_settings().api_prefix}/auth/login")

DbSession = Annotated[Session, Depends(get_db)]
SessionFactory = Annotated[sessionmaker, Depends(get_session_factory)]


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], db: DbSession) -> User:
    """Turn the 'Authorization: Bearer <token>' header into the logged-in User, or reply 401."""
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        user_id = decode_access_token(token)
    except InvalidTokenError:
        raise credentials_error from None

    user = db.get(User, user_id)
    if user is None:  # token is valid but the account no longer exists
        raise credentials_error
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]

MarketData = Annotated[MarketDataService, Depends(get_market_data_service)]
Filings = Annotated[FilingsSource | None, Depends(get_filings_source)]
ReportWriter = Annotated[LanguageModel | None, Depends(get_language_model)]


def market_data_errors(exc: MarketDataError) -> HTTPException:
    """Translate market data problems into HTTP replies."""
    if isinstance(exc, SymbolNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="The market data provider is not responding. Please try again in a minute.",
    )

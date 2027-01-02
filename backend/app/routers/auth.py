from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas import Preferences, Register
from ..security import check_password, current_user, hash_password, make_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


def profile(u: User):
    return {"email": u.email, "preferred_market": u.preferred_market, "analysis_period": u.analysis_period}


@router.post("/register", status_code=201)
def register(body: Register, db: Session = Depends(get_db)):
    user = User(email=body.email.lower(), password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Email already registered")
    return {"access_token": make_token(user.user_id)}


@router.post("/login")
def login(body: Register, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not check_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return {"access_token": make_token(user.user_id)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return profile(user)


@router.put("/preferences")
def preferences(body: Preferences, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.preferred_market, user.analysis_period = body.preferred_market, body.analysis_period
    db.commit()
    return profile(user)

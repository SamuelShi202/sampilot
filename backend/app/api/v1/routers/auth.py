import logging
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, HTTPException
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr

from app.core.config import settings
from app.integrations.redis_client import RedisClient

router = APIRouter()
logger = logging.getLogger(__name__)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


def _create_token(email: str) -> str:
    logger.debug("Creating JWT token", extra={"email": email})
    expires = datetime.now(UTC) + timedelta(minutes=settings.jwt_exp_minutes)
    payload = {"sub": email, "exp": expires}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


@router.post("/register", response_model=TokenResponse)
def register(payload: RegisterRequest) -> TokenResponse:
    logger.debug("Register called", extra={"email": payload.email})
    if len(payload.password or "") < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")

    redis_client = RedisClient()
    existing_hash = redis_client.get_user_credentials(payload.email)
    if existing_hash:
        raise HTTPException(status_code=409, detail="User already exists")

    password_hash = pwd_context.hash(payload.password)
    redis_client.set_user_credentials(payload.email, password_hash)

    token = _create_token(payload.email)
    redis_client.set_session(payload.email, token)
    return TokenResponse(access_token=token)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest) -> TokenResponse:
    logger.debug("Login called", extra={"email": payload.email})
    redis_client = RedisClient()
    if not payload.email:
        raise HTTPException(status_code=400, detail="Email is required")

    if not payload.password:
        raise HTTPException(status_code=400, detail="Password is required")

    stored_hash = redis_client.get_user_credentials(payload.email)
    if stored_hash:
        if not pwd_context.verify(payload.password, stored_hash):
            raise HTTPException(status_code=401, detail="Invalid email or password")
    elif payload.email != settings.user_name or payload.password != settings.user_password:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = _create_token(payload.email)
    redis_client.set_session(payload.email, token)
    return TokenResponse(access_token=token)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: LoginRequest) -> TokenResponse:
    logger.debug("Refresh called", extra={"email": payload.email})
    redis_client = RedisClient()
    stored_hash = redis_client.get_user_credentials(payload.email)
    if not stored_hash or not pwd_context.verify(payload.password, stored_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = _create_token(payload.email)
    redis_client.set_session(payload.email, token)
    return TokenResponse(access_token=token)


@router.post("/logout")
def logout(payload: LoginRequest) -> dict[str, str]:
    logger.debug("Logout called", extra={"email": payload.email})
    RedisClient().delete_session(payload.email)
    return {"message": "logged out"}

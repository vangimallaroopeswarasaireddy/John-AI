"""Authentication routes with Argon2id/scrypt hashing and refresh-token rotation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.api.schemas import (
    GoogleLoginRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserProfile,
)
from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.auth.rate_limit import limit_auth
from app.auth.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.config import get_settings
from app.database.models import RefreshToken, User
from app.database.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])

GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
_google_certs_cache: dict[str, dict] = {}


async def _fetch_google_certs() -> dict[str, dict]:
    """Fetch Google's public OAuth 2.0 JWKS certs keyed by kid."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(GOOGLE_CERTS_URL)
        resp.raise_for_status()
        data = resp.json()
    keys = data.get("keys", [])
    return {k["kid"]: k for k in keys if isinstance(k, dict) and k.get("kid")}


async def _verify_google_id_token(id_token: str, expected_client_id: str) -> dict:
    """Cryptographically verify a Google Identity Services ID token (RS256)."""
    global _google_certs_cache

    try:
        unverified_header = jwt.get_unverified_header(id_token)
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed Google ID token.",
        ) from exc

    kid = unverified_header.get("kid")
    if not kid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google ID token is missing key identifier.",
        )

    jwk = _google_certs_cache.get(kid)
    if jwk is None:
        try:
            _google_certs_cache = await _fetch_google_certs()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to reach Google signing certificates.",
            ) from exc
        jwk = _google_certs_cache.get(kid)

    if jwk is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google ID token signing key is not recognized.",
        )

    try:
        claims = jwt.decode(
            id_token,
            jwk,
            algorithms=["RS256"],
            audience=expected_client_id,
            options={"verify_at_hash": False, "require_exp": True},
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google ID token.",
        ) from exc

    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google token issuer.",
        )

    email = claims.get("email")
    email_verified = claims.get("email_verified")
    if not isinstance(email, str) or not email.strip() or email_verified not in (True, "true"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email must be present and verified.",
        )

    return claims


def _issue_session_tokens(
    db: Session,
    user: User,
    device_name: str,
) -> TokenResponse:
    settings = get_settings()
    access_token, expires_in = create_access_token(user.id, user.email)
    raw_refresh = generate_refresh_token()
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.john_refresh_token_days)

    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_refresh),
            device_name=device_name[:120],
            expires_at=expires_at,
        )
    )
    db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=UserProfile.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    _: None = Depends(limit_auth),
) -> TokenResponse:
    settings = get_settings()
    if not settings.john_allow_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="New account registration is disabled.",
        )

    normalized_email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    record_audit_event(
        db,
        user_id=user.id,
        event_type="auth",
        resource="account",
        action="register",
        status="success",
        details=f"device={payload.device_name}",
    )
    return _issue_session_tokens(db, user, payload.device_name)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    _: None = Depends(limit_auth),
) -> TokenResponse:
    normalized_email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        record_audit_event(
            db,
            user_id=user.id if user else None,
            event_type="auth",
            resource="session",
            action="login",
            status="denied",
            details=f"email={normalized_email}",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled.",
        )

    record_audit_event(
        db,
        user_id=user.id,
        event_type="auth",
        resource="session",
        action="login",
        status="success",
        details=f"device={payload.device_name}",
    )
    return _issue_session_tokens(db, user, payload.device_name)


@router.post("/google", response_model=TokenResponse)
async def google_login(
    payload: GoogleLoginRequest,
    db: Session = Depends(get_db),
    _: None = Depends(limit_auth),
) -> TokenResponse:
    settings = get_settings()
    client_id = settings.google_client_id.strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Google Sign-In is not configured on the backend. "
                "Set GOOGLE_CLIENT_ID in .env and restart the backend."
            ),
        )

    try:
        claims = await _verify_google_id_token(payload.credential, client_id)
    except HTTPException as exc:
        record_audit_event(
            db,
            user_id=None,
            event_type="auth",
            resource="session",
            action="google_login",
            status="denied",
            details=exc.detail,
        )
        raise

    normalized_email = str(claims["email"]).lower().strip()
    display_name = str(claims.get("name") or normalized_email.split("@")[0]).strip()[:120]

    user = db.query(User).filter(User.email == normalized_email).first()
    if user is None:
        user = User(
            email=normalized_email,
            full_name=display_name or "Operator",
            hashed_password=hash_password(secrets.token_urlsafe(32)),
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        record_audit_event(
            db,
            user_id=user.id,
            event_type="auth",
            resource="account",
            action="google_register",
            status="success",
            details=f"device={payload.device_name}",
        )

    if not user.is_active:
        record_audit_event(
            db,
            user_id=user.id,
            event_type="auth",
            resource="session",
            action="google_login",
            status="denied",
            details="account_disabled",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled.",
        )

    record_audit_event(
        db,
        user_id=user.id,
        event_type="auth",
        resource="session",
        action="google_login",
        status="success",
        details=f"device={payload.device_name}",
    )
    return _issue_session_tokens(db, user, payload.device_name)


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
    _: None = Depends(limit_auth),
) -> TokenResponse:
    token_hash = hash_refresh_token(payload.refresh_token)
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()

    if stored is None or stored.revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked refresh token.",
        )

    expires_at = stored.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        stored.revoked = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired.",
        )

    user = db.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )

    # Rotate refresh token (single-use)
    stored.revoked = True
    db.commit()
    return _issue_session_tokens(db, user, payload.device_name)


@router.post("/logout")
def logout(
    payload: LogoutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.refresh_token:
        token_hash = hash_refresh_token(payload.refresh_token)
        stored = (
            db.query(RefreshToken)
            .filter(
                RefreshToken.token_hash == token_hash,
                RefreshToken.user_id == current_user.id,
            )
            .first()
        )
        if stored is not None:
            stored.revoked = True
            db.commit()
    else:
        db.query(RefreshToken).filter(
            RefreshToken.user_id == current_user.id,
            RefreshToken.revoked.is_(False),
        ).update({"revoked": True})
        db.commit()

    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="auth",
        resource="session",
        action="logout",
        status="success",
    )
    return {"status": "logged_out"}


@router.get("/me", response_model=UserProfile)
def me(current_user: User = Depends(get_current_user)) -> UserProfile:
    return UserProfile.model_validate(current_user)

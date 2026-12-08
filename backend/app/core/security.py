"""Server-side Firebase authentication and rate-limit guards for mutation/admin endpoints."""

import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from app.core.config import Settings, get_settings
from app.core.firebase_auth import (
    AuthenticatedOperator,
    FirebaseAuthVerificationError,
    FirebaseTokenVerifier,
    get_firebase_token_verifier,
)
from app.core.rate_limit import InMemoryRateLimiter


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def require_operator_auth(
    verifier: Annotated[FirebaseTokenVerifier, Depends(get_firebase_token_verifier)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> AuthenticatedOperator:
    """Authenticate operators strictly via verified Firebase ID tokens.

    Security boundaries:
    - Never trusts X-Operator-Id or unauthenticated demonstration headers.
    - Requires `Authorization: Bearer <Firebase_ID_Token>` on every protected endpoint.
    - Verifies token signature, expiration, issuer, audience, and revocation status
      via Firebase Admin SDK.
    """
    token = _extract_bearer_token(authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a Firebase ID token via Authorization: Bearer <token>.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        return verifier.verify_id_token(token)
    except FirebaseAuthVerificationError as exc:
        headers = (
            {"WWW-Authenticate": "Bearer"}
            if exc.status_code == status.HTTP_401_UNAUTHORIZED
            else None
        )
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
            headers=headers,
        ) from exc


def require_operator_in_production(
    settings: Annotated[Settings, Depends(get_settings)],
    verifier: Annotated[FirebaseTokenVerifier, Depends(get_firebase_token_verifier)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> AuthenticatedOperator | None:
    """Enforce Firebase operator authentication on operational reads in production mode."""
    if settings.app_mode != "production":
        return None
    return require_operator_auth(verifier=verifier, authorization=authorization)


def require_admin_auth(
    settings: Annotated[Settings, Depends(get_settings)],
    verifier: Annotated[FirebaseTokenVerifier, Depends(get_firebase_token_verifier)],
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> AuthenticatedOperator:
    """Strictly authorize administrator operations via Firebase admin claim or ADMIN_API_KEY."""
    bearer_token = _extract_bearer_token(authorization)
    if bearer_token:
        try:
            operator = verifier.verify_id_token(bearer_token)
        except FirebaseAuthVerificationError as exc:
            headers = (
                {"WWW-Authenticate": "Bearer"}
                if exc.status_code == status.HTTP_401_UNAUTHORIZED
                else None
            )
            raise HTTPException(
                status_code=exc.status_code,
                detail=exc.detail,
                headers=headers,
            ) from exc

        if operator.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator privileges required.",
            )
        return operator

    admin_secret = (
        settings.admin_api_key.get_secret_value()
        if settings.admin_api_key is not None
        else ""
    )
    if admin_secret.strip() and x_api_key and x_api_key.strip():
        if hmac.compare_digest(x_api_key.strip(), admin_secret):
            return AuthenticatedOperator(
                uid="admin:api_key",
                email=None,
                email_verified=True,
                role="admin",
                auth_provider="admin_api_key",
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid administrator API key.",
        )

    if not admin_secret.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required (Firebase admin claim or ADMIN_API_KEY).",
            headers={"WWW-Authenticate": "Bearer"},
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing administrator credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def enforce_mutation_rate_limit(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Enforce process-local sliding-window rate limits on mutation endpoints."""
    if not settings.rate_limit_enabled:
        return
    limiter: InMemoryRateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        return
    client_ip = request.client.host if request.client else "unknown"
    bucket_key = f"{client_ip}:{request.url.path}"
    allowed, retry_after = limiter.check(bucket_key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded for mutation endpoint. Please retry shortly.",
            headers={"Retry-After": str(retry_after)},
        )

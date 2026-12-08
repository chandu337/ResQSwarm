"""Firebase Authentication token verification for FastAPI endpoints."""

from threading import Lock
from typing import Annotated, Any, Literal

import firebase_admin
from fastapi import Depends, status
from firebase_admin import auth
from firebase_admin.exceptions import FirebaseError
from google.auth.exceptions import DefaultCredentialsError
from pydantic import BaseModel, Field, SecretStr

from app.core.config import Settings, get_settings
from app.core.firebase_credentials import (
    build_firebase_admin_credential,
    service_account_cache_tag,
)

_APP_INIT_LOCK = Lock()


class AuthenticatedOperator(BaseModel):
    """Verified operator identity extracted from a Firebase ID token."""

    uid: str = Field(..., min_length=1)
    email: str | None = None
    email_verified: bool = False
    role: Literal["operator", "admin"] = "operator"
    auth_provider: str = "firebase"


class FirebaseAuthVerificationError(Exception):
    """Structured error raised when Firebase ID token verification fails."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _get_or_init_firebase_app(
    project_id: str,
    service_account_json: str | SecretStr | None = None,
) -> firebase_admin.App:
    """Safely initialize or reuse a named Firebase Admin App (service-account JSON or ADC)."""
    clean_project = project_id.strip()
    cache_tag = service_account_cache_tag(service_account_json)
    app_name = (
        f"resqswarm-{clean_project}"
        if cache_tag == "adc"
        else f"resqswarm-{clean_project}-{cache_tag}"
    )
    with _APP_INIT_LOCK:
        try:
            return firebase_admin.get_app(app_name)
        except ValueError:
            credential = build_firebase_admin_credential(service_account_json)
            return firebase_admin.initialize_app(
                credential=credential,
                options={"projectId": clean_project},
                name=app_name,
            )


class FirebaseTokenVerifier:
    """Verifies Firebase ID tokens via Firebase Admin SDK using service account JSON or ADC."""

    def __init__(
        self,
        *,
        project_id: str | None,
        check_revoked: bool = True,
        service_account_json: str | SecretStr | None = None,
    ) -> None:
        self._project_id = project_id.strip() if project_id and project_id.strip() else None
        self._check_revoked = check_revoked
        self._service_account_json = service_account_json

    def verify_id_token(self, id_token: str) -> AuthenticatedOperator:
        """Verify Firebase ID token signature, expiry, issuer, audience, and revocation."""
        token = id_token.strip()
        if not token:
            raise FirebaseAuthVerificationError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing Firebase ID token.",
            )

        if self._project_id is None:
            raise FirebaseAuthVerificationError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="FIREBASE_PROJECT_ID must be configured for Firebase authentication.",
            )

        try:
            app = _get_or_init_firebase_app(
                self._project_id,
                service_account_json=self._service_account_json,
            )
            decoded: dict[str, Any] = auth.verify_id_token(
                token,
                app=app,
                check_revoked=self._check_revoked,
            )
        except auth.ExpiredIdTokenError as exc:
            raise FirebaseAuthVerificationError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Firebase ID token has expired. Please sign in again.",
            ) from exc
        except auth.RevokedIdTokenError as exc:
            raise FirebaseAuthVerificationError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Firebase ID token has been revoked. Please sign in again.",
            ) from exc
        except auth.UserDisabledError as exc:
            raise FirebaseAuthVerificationError(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Operator Firebase account is disabled.",
            ) from exc
        except (auth.InvalidIdTokenError, ValueError, TypeError) as exc:
            msg = str(exc)
            if "FIREBASE_SERVICE_ACCOUNT_JSON" in msg:
                raise FirebaseAuthVerificationError(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Firebase authentication credentials are misconfigured.",
                ) from exc
            raise FirebaseAuthVerificationError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Firebase ID token.",
            ) from exc
        except auth.CertificateFetchError as exc:
            raise FirebaseAuthVerificationError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to fetch Firebase verification certificates.",
            ) from exc
        except DefaultCredentialsError as exc:
            raise FirebaseAuthVerificationError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Firebase Admin SDK requires Application Default Credentials "
                    "when token revocation checking is enabled."
                ),
            ) from exc
        except FirebaseError as exc:
            raise FirebaseAuthVerificationError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Firebase authentication verification service is unavailable.",
            ) from exc

        uid = str(decoded.get("uid") or decoded.get("sub") or "").strip()
        if not uid:
            raise FirebaseAuthVerificationError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Firebase ID token payload: missing subject.",
            )

        raw_email = decoded.get("email")
        email = str(raw_email) if isinstance(raw_email, str) and raw_email.strip() else None
        email_verified = bool(decoded.get("email_verified", False))
        is_admin = bool(decoded.get("admin") is True or decoded.get("role") == "admin")
        firebase_meta = decoded.get("firebase")
        sign_in_provider = (
            str(firebase_meta.get("sign_in_provider", "firebase"))
            if isinstance(firebase_meta, dict)
            else "firebase"
        )

        return AuthenticatedOperator(
            uid=uid,
            email=email,
            email_verified=email_verified,
            role="admin" if is_admin else "operator",
            auth_provider=sign_in_provider,
        )


def get_firebase_token_verifier(
    settings: Annotated[Settings, Depends(get_settings)],
) -> FirebaseTokenVerifier:
    """FastAPI dependency returning a configured FirebaseTokenVerifier."""
    return FirebaseTokenVerifier(
        project_id=settings.firebase_project_id,
        check_revoked=settings.firebase_check_revoked,
        service_account_json=settings.firebase_service_account_json,
    )

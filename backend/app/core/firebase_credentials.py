"""Shared Firebase service-account JSON loader with safe ADC fallback."""

import hashlib
import json
from typing import Any

from firebase_admin import credentials as fb_credentials
from google.oauth2 import service_account
from pydantic import SecretStr

_REQUIRED_SA_FIELDS = ("type", "project_id", "private_key", "client_email")


def _unwrap_secret(raw_json: str | SecretStr | None) -> str:
    if raw_json is None:
        return ""
    if isinstance(raw_json, SecretStr):
        return raw_json.get_secret_value().strip()
    return raw_json.strip()


def service_account_cache_tag(raw_json: str | SecretStr | None) -> str:
    """Return a non-secret cache suffix differentiating ADC vs service-account apps."""
    raw = _unwrap_secret(raw_json)
    if not raw:
        return "adc"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def parse_service_account_info(raw_json: str | SecretStr | None) -> dict[str, Any] | None:
    """Parse and validate a Firebase/GCP service-account JSON payload if configured.

    Returns None when unset so local development and Cloud Run continue using ADC.
    Never includes raw secret material in raised error messages.
    """
    raw = _unwrap_secret(raw_json)
    if not raw:
        return None

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid FIREBASE_SERVICE_ACCOUNT_JSON: malformed JSON payload.") from exc

    if not isinstance(parsed, dict):
        raise TypeError("Invalid FIREBASE_SERVICE_ACCOUNT_JSON: expected a JSON object.")

    missing = [
        field
        for field in _REQUIRED_SA_FIELDS
        if not isinstance(parsed.get(field), str) or not str(parsed.get(field)).strip()
    ]
    if missing:
        raise ValueError(
            "Invalid FIREBASE_SERVICE_ACCOUNT_JSON: missing required service-account fields."
        )

    if parsed.get("type") != "service_account":
        raise ValueError(
            "Invalid FIREBASE_SERVICE_ACCOUNT_JSON: credential type must be service_account."
        )

    normalized = dict(parsed)
    normalized["private_key"] = str(normalized["private_key"]).replace("\\n", "\n")
    return normalized


def build_firebase_admin_credential(
    raw_json: str | SecretStr | None,
) -> fb_credentials.Base | None:
    """Build a Firebase Admin Certificate credential when JSON is provided, else None (ADC)."""
    info = parse_service_account_info(raw_json)
    if info is None:
        return None
    return fb_credentials.Certificate(info)


def build_firestore_credentials(
    raw_json: str | SecretStr | None,
) -> service_account.Credentials | None:
    """Build google-auth Credentials for Firestore when JSON is provided, else None (ADC)."""
    info = parse_service_account_info(raw_json)
    if info is None:
        return None
    return service_account.Credentials.from_service_account_info(info)

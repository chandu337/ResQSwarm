"""Focused tests for Vercel backend entrypoint, service-account JSON loading, and ADC fallback."""

import importlib.util
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from app.core.config import Settings, get_settings
from app.core.firebase_auth import FirebaseAuthVerificationError, FirebaseTokenVerifier
from app.core.firebase_credentials import (
    build_firebase_admin_credential,
    build_firestore_credentials,
    parse_service_account_info,
)
from app.core.logging import redact_secrets
from app.main import create_app
from app.repositories.firestore_repo import create_firestore_repositories
from fastapi import FastAPI
from fastapi.testclient import TestClient

_SYNTHETIC_SA_DICT = {
    "type": "service_account",
    "project_id": "resqswarm",
    "private_key_id": "synthetic-key-id",
    "private_key": "synthetic-line-1\\nsynthetic-line-2",
    "client_email": "vercel-runner@resqswarm.iam.gserviceaccount.com",
    "client_id": "1234567890",
}


def test_vercel_entrypoint_and_config_valid() -> None:
    """backend/vercel.json and backend/api/index.py expose the FastAPI app cleanly."""
    backend_dir = Path(__file__).resolve().parents[1]
    vercel_config = json.loads((backend_dir / "vercel.json").read_text(encoding="utf-8"))

    assert vercel_config["builds"] == [{"src": "api/index.py", "use": "@vercel/python"}]
    assert vercel_config["routes"] == [{"src": "/(.*)", "dest": "api/index.py"}]

    spec = importlib.util.spec_from_file_location(
        "vercel_api_index", backend_dir / "api" / "index.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert isinstance(module.app, FastAPI)
    health = TestClient(module.app).get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "operational"


def test_service_account_json_validation_and_secret_redaction() -> None:
    """Credential helper validates structure, normalizes newlines, and falls back to ADC when unset."""
    assert parse_service_account_info(None) is None
    assert parse_service_account_info("   ") is None
    assert build_firebase_admin_credential(None) is None
    assert build_firestore_credentials(None) is None

    with pytest.raises(ValueError, match="malformed JSON"):
        parse_service_account_info("{not-valid-json-secret")

    with pytest.raises(ValueError, match="missing required"):
        parse_service_account_info(json.dumps({"type": "service_account"}))

    with pytest.raises(ValueError, match="type must be service_account"):
        parse_service_account_info(
            json.dumps({**_SYNTHETIC_SA_DICT, "type": "authorized_user"})
        )

    raw_json = json.dumps(_SYNTHETIC_SA_DICT)
    parsed = parse_service_account_info(raw_json)
    assert parsed is not None
    assert parsed["private_key"] == "synthetic-line-1\nsynthetic-line-2"

    settings = Settings(FIREBASE_SERVICE_ACCOUNT_JSON=raw_json)
    assert "synthetic-line-1" not in repr(settings)
    scrubbed = redact_secrets(raw_json)
    assert "synthetic-line-1" not in scrubbed


def test_firebase_auth_and_firestore_support_service_account_json_or_adc() -> None:
    """Explicit FIREBASE_SERVICE_ACCOUNT_JSON builds credentials; None preserves ADC."""
    raw_json = json.dumps(_SYNTHETIC_SA_DICT)
    fake_fb_cred = object()
    fake_fb_app = MagicMock()
    fake_fs_cred = object()
    fake_fs_client = MagicMock()

    with (
        patch(
            "app.core.firebase_credentials.fb_credentials.Certificate",
            return_value=fake_fb_cred,
        ) as cert_mock,
        patch(
            "app.core.firebase_auth.firebase_admin.initialize_app",
            return_value=fake_fb_app,
        ) as init_app_mock,
        patch("app.core.firebase_auth.auth.verify_id_token") as verify_mock,
    ):
        verify_mock.return_value = {
            "uid": "vercel-op-1",
            "email": "operator@resqswarm.org",
            "email_verified": True,
        }
        verifier = FirebaseTokenVerifier(
            project_id="resqswarm",
            check_revoked=True,
            service_account_json=raw_json,
        )
        op = verifier.verify_id_token("valid-token")
        assert op.uid == "vercel-op-1"
        cert_mock.assert_called_once()
        init_app_mock.assert_called_once()
        assert init_app_mock.call_args.kwargs["credential"] is fake_fb_cred
        verify_mock.assert_called_once_with("valid-token", app=fake_fb_app, check_revoked=True)

    # Malformed service account JSON fails closed with 503
    bad_verifier = FirebaseTokenVerifier(
        project_id="resqswarm",
        check_revoked=True,
        service_account_json="bad-json",
    )
    with pytest.raises(FirebaseAuthVerificationError) as exc_info:
        bad_verifier.verify_id_token("some-token")
    assert exc_info.value.status_code == 503

    # Firestore uses Certificate/SA credentials when provided, and ADC (credentials=None) when omitted
    with (
        patch(
            "app.core.firebase_credentials.service_account.Credentials.from_service_account_info",
            return_value=fake_fs_cred,
        ) as fs_cred_mock,
        patch(
            "app.repositories.firestore_repo.firestore.Client",
            return_value=fake_fs_client,
        ) as fs_client_mock,
    ):
        create_firestore_repositories(
            project_id="resqswarm",
            database="(default)",
            service_account_json=raw_json,
        )
        fs_cred_mock.assert_called_once()
        assert fs_client_mock.call_args.kwargs["credentials"] is fake_fs_cred

        fs_client_mock.reset_mock()
        prod_settings = Settings(
            APP_MODE="production",
            PERSISTENCE_BACKEND="firestore",
            FIREBASE_PROJECT_ID="resqswarm",
            FIREBASE_CHECK_REVOKED=True,
            ALLOW_DEMO_RESET=False,
            GEMINI_ENABLED=False,
            SERVE_STATIC_FRONTEND=False,
            FIREBASE_SERVICE_ACCOUNT_JSON=None,
        )
        prod_app = create_app(settings=prod_settings)
        prod_app.dependency_overrides[get_settings] = lambda: prod_settings
        assert fs_client_mock.call_args.kwargs["credentials"] is None
        assert prod_app.state.gemini_client.is_enabled is False
        assert TestClient(prod_app).get("/api/v1/health").json()["app_mode"] == "production"

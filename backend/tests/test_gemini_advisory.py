"""Tests for optional Gemini advisory integration and deterministic fallbacks."""

import asyncio
import json

import httpx
from app.agents import CentralOrchestrator, CoordinationRunRequest
from app.clients import (
    GeminiAdvisoryClient,
    OpenMeteoClient,
    OperationalSummaryInput,
)
from app.core.config import Settings, get_settings
from app.core.firebase_auth import AuthenticatedOperator, get_firebase_token_verifier
from app.main import create_app
from app.models import UrgencyLevel
from app.repositories import create_seeded_repositories
from fastapi.testclient import TestClient


async def test_gemini_disabled_uses_deterministic_fallback() -> None:
    """When disabled or missing API key, deterministic outputs return without external AI."""
    client = GeminiAdvisoryClient(enabled=False, api_key=None)
    assert client.is_enabled is False

    note_res = await client.interpret_relief_notes(
        "Urgent drinking water and trauma kits needed; village cut off.",
        allowed_skus=["WATER-10L", "FOOD-KIT", "MED-KIT", "BLANKET-TH"],
    )
    assert note_res.used_external_ai is False
    assert "WATER-10L" in note_res.suggested_skus
    assert "MED-KIT" in note_res.suggested_skus
    assert note_res.urgency_hint == "high"

    summary_res = await client.summarize_operational_run(
        OperationalSummaryInput(
            destination_name="Alderbrook Village",
            workflow_state="completed",
            supplier_name="Northridge",
            vehicle_callsign="RESQ-4X4-01",
            route_codes=["RS-01", "RS-05"],
            distance_km="17.300",
            blocked_roads_avoided=2,
        )
    )
    assert summary_res.used_external_ai is False
    assert "Alderbrook Village" in summary_res.executive_summary
    assert "RS-01 -> RS-05" in summary_res.executive_summary


async def test_gemini_valid_response_and_sku_filtering() -> None:
    """Valid Gemini JSON response is schema-validated and filters non-catalog SKUs."""
    async def valid_generator(prompt: str, schema: type) -> str:
        return json.dumps(
            {
                "suggested_skus": ["WATER-10L", "INVENTED-SKU", "MED-KIT"],
                "urgency_hint": "critical",
                "summary": "Immediate potable water and trauma supplies requested.",
            }
        )

    client = GeminiAdvisoryClient(enabled=True, raw_generator=valid_generator)
    res = await client.interpret_relief_notes(
        "Critical flooding; need water and medical kits",
        allowed_skus=["WATER-10L", "MED-KIT"],
    )
    assert res.used_external_ai is True
    assert res.suggested_skus == ["WATER-10L", "MED-KIT"]
    assert res.urgency_hint == "critical"


async def test_gemini_malformed_timeout_and_error_fall_back_safely() -> None:
    """Malformed JSON, timeouts, and SDK errors all degrade cleanly to deterministic mode."""
    allowed = ["WATER-10L", "FOOD-KIT", "MED-KIT", "BLANKET-TH"]

    # 1. Malformed JSON
    malformed_client = GeminiAdvisoryClient(
        enabled=True,
        raw_generator=lambda p, s: _async_return("not valid json {{{"),
    )
    res_malformed = await malformed_client.interpret_relief_notes("Need water", allowed)
    assert res_malformed.used_external_ai is False
    assert "WATER-10L" in res_malformed.suggested_skus

    # 2. Timeout exceeded
    async def slow_generator(prompt: str, schema: type) -> str:
        await asyncio.sleep(1.5)
        return "{}"

    timeout_client = GeminiAdvisoryClient(
        enabled=True,
        timeout_seconds=0.05,
        raw_generator=slow_generator,
    )
    res_timeout = await timeout_client.summarize_operational_run(
        OperationalSummaryInput(
            destination_name="Cedarford Crossing",
            workflow_state="completed",
            route_codes=["RS-01", "RS-06", "RS-08"],
            distance_km="34.700",
        )
    )
    assert res_timeout.used_external_ai is False
    assert "Cedarford Crossing" in res_timeout.executive_summary

    # 3. Runtime API error
    async def failing_generator(prompt: str, schema: type) -> str:
        raise RuntimeError("Simulated Gemini 429 quota exceeded")

    error_client = GeminiAdvisoryClient(enabled=True, raw_generator=failing_generator)
    res_error = await error_client.interpret_relief_notes("Need blankets", allowed)
    assert res_error.used_external_ai is False
    assert "BLANKET-TH" in res_error.suggested_skus


async def test_orchestrator_uses_optional_gemini_summary_without_affecting_determinism() -> None:
    """Orchestrator enriches summary when Gemini succeeds and marks tracking trace."""
    async def narrative_gen(prompt: str, schema: type) -> str:
        return json.dumps(
            {
                "executive_summary": "Gemini advisory: Dispatched RESQ-4X4-01 along RS-01 -> RS-05.",
                "decision_explanation": "All deterministic checks passed.",
            }
        )

    repos = create_seeded_repositories()
    weather = OpenMeteoClient(
        http_client=httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    200,
                    json={
                        "latitude": 14.25,
                        "longitude": 76.22,
                        "current": {"time": "2026-12-08T06:00", "temperature_2m": 24.0},
                    },
                )
            )
        )
    )
    gemini = GeminiAdvisoryClient(enabled=True, raw_generator=narrative_gen)
    orchestrator = CentralOrchestrator(repos, weather_client=weather, gemini_client=gemini)
    crit_req = next(
        r for r in repos.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.CRITICAL
    )

    run = await orchestrator.coordinate(
        CoordinationRunRequest(request_id=crit_req.id, idempotency_key="gemini-enrich-01")
    )
    assert run.success is True
    assert run.tracking_summary is not None
    assert run.tracking_summary.operational_summary.startswith("Gemini advisory:")
    assert run.traces[-1].used_external_ai is True
    assert all(t.used_external_ai is False for t in run.traces[:-1])


def test_interpret_notes_endpoint_auth_and_fallback() -> None:
    """POST /api/v1/coordination/interpret-notes enforces Firebase auth and never leaks API key."""
    settings = Settings(
        APP_MODE="demonstration",
        FIREBASE_PROJECT_ID="resqswarm",
        GEMINI_ENABLED=False,
        GEMINI_API_KEY="secret-gemini-key-value",
    )
    repos = create_seeded_repositories()
    app = create_app(settings=settings, repositories=repos)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_firebase_token_verifier] = lambda: type(
        "_StubVerifier",
        (),
        {
            "verify_id_token": staticmethod(
                lambda _tok: AuthenticatedOperator(
                    uid="op-gemini-1",
                    email="dispatcher@resqswarm.org",
                    email_verified=True,
                    role="operator",
                )
            )
        },
    )()
    client = TestClient(app)

    unauth = client.post(
        "/api/v1/coordination/interpret-notes",
        json={"notes": "Need drinking water"},
    )
    assert unauth.status_code == 401

    ok = client.post(
        "/api/v1/coordination/interpret-notes",
        headers={"Authorization": "Bearer test-firebase-token"},
        json={"notes": "Urgent drinking water and blankets needed"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["used_external_ai"] is False
    assert "WATER-10L" in body["suggested_skus"]
    assert "secret-gemini-key-value" not in ok.text


async def _async_return(value: str) -> str:
    return value

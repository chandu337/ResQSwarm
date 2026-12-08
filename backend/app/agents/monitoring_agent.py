"""Agent 1: Disaster Monitoring Agent."""

from app.agents.base import AgentExecutionStepResult, BaseAgent
from app.agents.contracts import (
    DisasterAssessment,
    MonitoringInput,
    RoadHazardNotice,
)
from app.clients import OpenMeteoClient
from app.engines import assess_weather_risk
from app.models import ActivityStatus, AgentRole, DataSourceType, RoadStatus
from app.repositories import RoadRepository


class DisasterMonitoringAgent(BaseAgent[MonitoringInput, DisasterAssessment]):
    """Monitors emergency context, weather telemetry, weather risk, and road hazards."""

    agent_id = "agent-1-disaster-monitoring"
    agent_name = "Disaster Monitoring Agent"
    agent_role = AgentRole.DISASTER_MONITORING
    description = (
        "Retrieves weather observations/forecasts, calculates weather-derived risk, "
        "and inventories verified road closures and operator-reported hazards."
    )
    input_model = MonitoringInput
    output_model = DisasterAssessment

    def __init__(
        self,
        road_repo: RoadRepository,
        weather_client: OpenMeteoClient | None = None,
    ) -> None:
        self._road_repo = road_repo
        self._weather_client = weather_client or OpenMeteoClient()

    def _summarize_input(self, agent_input: MonitoringInput) -> str:
        return (
            f"Emergency '{agent_input.emergency.title}' "
            f"(severity={agent_input.emergency.severity})"
        )

    async def _run(
        self, agent_input: MonitoringInput
    ) -> AgentExecutionStepResult[DisasterAssessment]:
        emergency = agent_input.emergency
        snapshot = await self._weather_client.fetch_weather(
            emergency.epicenter.latitude,
            emergency.epicenter.longitude,
            region_name=emergency.epicenter.region or emergency.epicenter.name or "Emergency Zone",
            force_refresh=agent_input.force_weather_refresh,
        )
        weather_risk = assess_weather_risk(snapshot)

        segments = self._road_repo.list_segments()
        hazards: list[RoadHazardNotice] = []
        blocked_codes: list[str] = []
        provenance_set: set[DataSourceType] = {
            emergency.provenance,
            snapshot.observation.provenance,
            weather_risk.provenance,
        }
        if snapshot.forecast_points:
            provenance_set.add(snapshot.forecast_points[0].provenance)

        for seg in segments:
            if seg.status != RoadStatus.OPEN or seg.closure_verified:
                hazards.append(
                    RoadHazardNotice(
                        segment_id=seg.id,
                        code=seg.code,
                        name=seg.name,
                        status=seg.status,
                        closure_verified=seg.closure_verified,
                        reason=seg.hazard_reason,
                        provenance=seg.provenance,
                    )
                )
                provenance_set.add(seg.provenance)
                if seg.status == RoadStatus.BLOCKED or seg.closure_verified:
                    blocked_codes.append(seg.code)

        blocked_codes.sort()
        warnings: list[str] = []
        if blocked_codes:
            warnings.append(
                f"{len(blocked_codes)} verified/blocked road segment(s): {', '.join(blocked_codes)}."
            )
        if weather_risk.risk_level in {"moderate", "high"}:
            warnings.append(
                f"Weather-derived risk is {weather_risk.risk_level.upper()} "
                f"(score={weather_risk.risk_score}); this does NOT confirm physical flooding."
            )
        if snapshot.is_fallback:
            warnings.append("Weather client operated in offline demonstration fallback mode.")

        precautions = [
            "Exclude all verified blocked road segments during route selection.",
            (
                "Treat Open-Meteo weather metrics and weather-derived risk as advisory only; "
                "verify local authority road closures before dispatch."
            ),
        ]
        if weather_risk.risk_level == "high":
            precautions.append(
                "Prefer flood-capable vehicles on low-lying corridors where high rainfall risk is estimated."
            )

        summary = (
            f"Assessed emergency severity {emergency.severity}/5; "
            f"weather-derived risk={weather_risk.risk_level} ({snapshot.source_label}); "
            f"{len(blocked_codes)} blocked road(s) and {len(hazards)} total road hazard(s) noted."
        )
        assessment = DisasterAssessment(
            emergency_id=emergency.id,
            emergency_title=emergency.title,
            severity=emergency.severity,
            weather_snapshot=snapshot,
            weather_risk=weather_risk,
            data_provenance=sorted(provenance_set, key=lambda p: p.value),
            known_road_hazards=hazards,
            blocked_segment_codes=blocked_codes,
            warnings=warnings,
            operational_precautions=precautions,
            summary=summary,
        )

        status = ActivityStatus.WARNING if warnings else ActivityStatus.COMPLETED
        return AgentExecutionStepResult(
            output=assessment,
            status=status,
            input_summary=self._summarize_input(agent_input),
            output_summary=summary,
            decision_explanation=(
                f"Evaluated weather ({snapshot.source_label}) -> weather_derived_risk="
                f"{weather_risk.risk_level}; identified {len(blocked_codes)} blocked segment(s)."
            ),
            provenance_tags=assessment.data_provenance,
            details={
                "weather_risk_level": weather_risk.risk_level,
                "weather_risk_score": str(weather_risk.risk_score),
                "weather_source": snapshot.source_label,
                "blocked_segments": blocked_codes,
                "hazard_count": len(hazards),
            },
        )

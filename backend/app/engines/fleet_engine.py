"""Deterministic fleet matching and capacity validation engine."""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from app.engines.contracts import FleetMatchResult, VehicleCandidateEvaluation
from app.engines.geo import haversine_km
from app.models import GeographicLocation, Vehicle, VehicleStatus


def match_fleet_vehicle(
    vehicles: Sequence[Vehicle],
    *,
    required_weight_kg: Decimal,
    required_volume_m3: Decimal,
    origin_location: GeographicLocation,
    requires_flood_capable: bool = False,
) -> FleetMatchResult:
    """Deterministically rank and select the best eligible transport vehicle.

    Never selects maintenance/unavailable vehicles, vehicles exceeding payload
    weight or volume limits, or non-flood-capable vehicles when flood capability
    is required. Does not mutate vehicle availability.
    """
    if required_weight_kg <= Decimal(0) or required_volume_m3 <= Decimal(0):
        return FleetMatchResult(
            feasible=False,
            selection_explanation=(
                "Cargo weight and volume requirements must both be positive to match a vehicle."
            ),
        )

    eligible: list[VehicleCandidateEvaluation] = []
    rejected: list[VehicleCandidateEvaluation] = []

    for vehicle in vehicles:
        reasons: list[str] = []
        if vehicle.status != VehicleStatus.AVAILABLE:
            reasons.append(f"Vehicle status is '{vehicle.status.value}', not available.")
        if vehicle.max_weight_kg < required_weight_kg:
            reasons.append(
                f"Payload weight {required_weight_kg} kg exceeds max capacity "
                f"{vehicle.max_weight_kg} kg."
            )
        if vehicle.max_volume_m3 < required_volume_m3:
            reasons.append(
                f"Cargo volume {required_volume_m3} m3 exceeds max volume "
                f"{vehicle.max_volume_m3} m3."
            )
        if requires_flood_capable and not vehicle.flood_capable:
            reasons.append("Route requires flood-capable vehicle, but flood_capable=False.")

        dispatch_distance = haversine_km(vehicle.current_location, origin_location)
        weight_util = (
            (required_weight_kg / vehicle.max_weight_kg) * Decimal(100)
        ).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        volume_util = (
            (required_volume_m3 / vehicle.max_volume_m3) * Decimal(100)
        ).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

        if reasons:
            rejected.append(
                VehicleCandidateEvaluation(
                    vehicle_id=vehicle.id,
                    callsign=vehicle.callsign,
                    vehicle_type=vehicle.vehicle_type,
                    current_node_id=vehicle.current_node_id,
                    eligible=False,
                    dispatch_distance_km=dispatch_distance,
                    weight_utilization_pct=weight_util,
                    volume_utilization_pct=volume_util,
                    flood_capable=vehicle.flood_capable,
                    rejection_reasons=reasons,
                )
            )
            continue

        # Lower score is better: prioritize closest dispatch distance, then best-fit utilization
        avg_util = (weight_util + volume_util) / Decimal(2)
        right_sizing_penalty = (Decimal(100) - avg_util) * Decimal("0.05")
        rank_score = (dispatch_distance + right_sizing_penalty).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        eligible.append(
            VehicleCandidateEvaluation(
                vehicle_id=vehicle.id,
                callsign=vehicle.callsign,
                vehicle_type=vehicle.vehicle_type,
                current_node_id=vehicle.current_node_id,
                eligible=True,
                dispatch_distance_km=dispatch_distance,
                weight_utilization_pct=weight_util,
                volume_utilization_pct=volume_util,
                flood_capable=vehicle.flood_capable,
                rank_score=rank_score,
            )
        )

    if not eligible:
        return FleetMatchResult(
            feasible=False,
            eligible_candidates=[],
            rejected_candidates=sorted(rejected, key=lambda c: c.callsign),
            selection_explanation=(
                f"No eligible vehicle found among {len(vehicles)} vehicle(s) "
                f"for {required_weight_kg} kg / {required_volume_m3} m3"
                + (" (flood-capable required)." if requires_flood_capable else ".")
            ),
        )

    eligible.sort(
        key=lambda c: (
            c.rank_score if c.rank_score is not None else Decimal(999999),
            c.dispatch_distance_km,
            c.callsign,
        )
    )
    selected = eligible[0]
    limiting_util = max(selected.weight_utilization_pct, selected.volume_utilization_pct)
    explanation = (
        f"Selected {selected.callsign} ({selected.vehicle_type.value}) at node "
        f"{selected.current_node_id}, {selected.dispatch_distance_km} km from origin, "
        f"weight utilization {selected.weight_utilization_pct}%, "
        f"volume utilization {selected.volume_utilization_pct}%."
    )

    return FleetMatchResult(
        feasible=True,
        selected_vehicle=selected,
        eligible_candidates=eligible,
        rejected_candidates=sorted(rejected, key=lambda c: c.callsign),
        capacity_utilization_pct=limiting_util,
        selection_explanation=explanation,
    )

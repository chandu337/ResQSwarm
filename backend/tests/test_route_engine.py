"""Unit tests for the hazard-aware A* route optimisation engine."""

from decimal import Decimal

from app.engines import RoutePenaltyConfig, find_hazard_aware_routes
from app.models import GeographicLocation, RoadSegment, RoadStatus
from app.repositories import create_seeded_repositories


def _custom_segment(
    code: str,
    from_node: str,
    to_node: str,
    from_lat_lng: tuple[float, float],
    to_lat_lng: tuple[float, float],
    distance_km: str,
    speed_kmh: str,
    *,
    status: RoadStatus = RoadStatus.OPEN,
    closure_verified: bool = False,
    flood_prone: bool = False,
) -> RoadSegment:
    return RoadSegment(
        code=code,
        name=f"Road {code}",
        from_node_id=from_node,
        to_node_id=to_node,
        from_location=GeographicLocation(latitude=from_lat_lng[0], longitude=from_lat_lng[1]),
        to_location=GeographicLocation(latitude=to_lat_lng[0], longitude=to_lat_lng[1]),
        distance_km=Decimal(distance_km),
        base_speed_kmh=Decimal(speed_kmh),
        status=status,
        closure_verified=closure_verified,
        flood_prone=flood_prone,
    )


def test_seeded_network_excludes_blocked_and_computes_consistent_metrics() -> None:
    """Seeded route from S-WEST to V-ALDER excludes blocked RS-04 and returns alternatives."""
    repos = create_seeded_repositories()
    roads = repos.roads.list_segments()
    road_map = {r.id: r for r in roads}

    result = find_hazard_aware_routes("S-WEST", "V-ALDER", roads)

    assert result.feasible is True
    assert result.selected_route is not None
    assert "RS-04" in result.blocked_segment_codes
    assert "RS-09" in result.blocked_segment_codes
    assert result.blocked_roads_avoided == 2
    assert "RS-04" not in result.selected_route.segment_codes
    assert "does NOT confirm physical road safety" in result.safety_disclaimer
    assert len(result.alternative_routes) >= 1

    # Verify exact sum of segment distances and travel times
    expected_dist = sum(road_map[sid].distance_km for sid in result.selected_route.segment_ids)
    expected_mins = sum(
        (road_map[sid].distance_km / road_map[sid].base_speed_kmh) * Decimal(60)
        for sid in result.selected_route.segment_ids
    ).quantize(Decimal("0.1"))
    assert result.selected_route.total_distance_km == expected_dist.quantize(Decimal("0.001"))
    assert result.selected_route.estimated_travel_minutes == expected_mins


def test_high_risk_penalty_prefers_safer_detour_and_labels_high_risk_when_used() -> None:
    """A* avoids high-risk shortcut when penalty outweighs shorter distance."""
    loc_a = (14.00, 76.00)
    loc_b = (14.05, 76.05)
    loc_c = (14.10, 76.10)

    # Direct N-A->N-C is shorter (10 km @ 60 km/h = 10 min), but HIGH_RISK (penalty 2.2x -> 22 cost)
    # Detour N-A->N-B->N-C is 14 km total @ 60 km/h = 14 min OPEN (14 cost < 22 cost)
    segments = [
        _custom_segment(
            "DIRECT-HR", "N-A", "N-C", loc_a, loc_c, "10.0", "60",
            status=RoadStatus.HIGH_RISK, flood_prone=True,
        ),
        _custom_segment("SAFE-1", "N-A", "N-B", loc_a, loc_b, "7.0", "60"),
        _custom_segment("SAFE-2", "N-B", "N-C", loc_b, loc_c, "7.0", "60"),
    ]

    result = find_hazard_aware_routes("N-A", "N-C", segments)
    assert result.feasible is True
    assert result.selected_route is not None
    assert result.selected_route.segment_codes == ["SAFE-1", "SAFE-2"]
    assert result.selected_route.contains_high_risk is False

    # Alternative should surface DIRECT-HR and clearly label it high-risk
    assert len(result.alternative_routes) == 1
    alt = result.alternative_routes[0]
    assert alt.segment_codes == ["DIRECT-HR"]
    assert alt.contains_high_risk is True
    assert alt.requires_flood_capable is True
    assert "CONTAINS_HIGH_RISK_ROAD" in alt.risk_labels


def test_configurable_penalty_changes_route_preference() -> None:
    """Custom penalty configuration can make a caution route preferred or avoided."""
    loc_a, loc_b, loc_c = (14.0, 76.0), (14.04, 76.04), (14.08, 76.08)
    segments = [
        _custom_segment("CAUT", "N-A", "N-C", loc_a, loc_c, "10.0", "60", status=RoadStatus.CAUTION),
        _custom_segment("OPEN-1", "N-A", "N-B", loc_a, loc_b, "6.0", "60"),
        _custom_segment("OPEN-2", "N-B", "N-C", loc_b, loc_c, "6.0", "60"),
    ]
    # With caution_multiplier=1.10 (11.0 < 12.0), CAUT is chosen
    lenient = find_hazard_aware_routes(
        "N-A", "N-C", segments, penalty_config=RoutePenaltyConfig(caution_multiplier=Decimal("1.10"))
    )
    assert lenient.selected_route is not None
    assert lenient.selected_route.segment_codes == ["CAUT"]

    # With caution_multiplier=1.50 (15.0 > 12.0), OPEN detour is chosen
    strict = find_hazard_aware_routes(
        "N-A", "N-C", segments, penalty_config=RoutePenaltyConfig(caution_multiplier=Decimal("1.50"))
    )
    assert strict.selected_route is not None
    assert strict.selected_route.segment_codes == ["OPEN-1", "OPEN-2"]


def test_no_feasible_route_when_only_path_is_blocked_never_falls_back() -> None:
    """If the only connecting road is blocked, engine returns feasible=False."""
    segments = [
        _custom_segment(
            "BLK-1", "N-A", "N-B", (14.0, 76.0), (14.1, 76.1), "5.0", "50",
            status=RoadStatus.BLOCKED, closure_verified=True,
        ),
    ]
    result = find_hazard_aware_routes("N-A", "N-B", segments)

    assert result.feasible is False
    assert result.selected_route is None
    assert result.blocked_roads_avoided == 1
    assert result.failure_reason is not None


def test_disconnected_graph_and_unknown_nodes_handled_gracefully() -> None:
    """Disconnected components and missing endpoints return structured failure."""
    segments = [
        _custom_segment("S-1", "N-A", "N-B", (14.0, 76.0), (14.05, 76.05), "5.0", "50"),
        _custom_segment("S-2", "N-C", "N-D", (14.2, 76.2), (14.25, 76.25), "5.0", "50"),
    ]

    disconnected = find_hazard_aware_routes("N-A", "N-D", segments)
    assert disconnected.feasible is False
    assert disconnected.selected_route is None
    assert "unreachable" in (disconnected.failure_reason or "").lower()

    unknown = find_hazard_aware_routes("N-A", "UNKNOWN-NODE", segments)
    assert unknown.feasible is False
    assert unknown.selected_route is None
    assert "UNKNOWN-NODE" in (unknown.failure_reason or "")

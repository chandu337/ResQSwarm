"""Hazard-aware A* route optimisation engine over RoadSegment graphs."""

import heapq
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from app.engines.contracts import RouteOption, RoutePenaltyConfig, RoutePlanResult
from app.engines.geo import haversine_km
from app.models import GeographicLocation, RoadSegment, RoadStatus


@dataclass(frozen=True)
class _DirectedEdge:
    """Internal directed edge representation for A* traversal."""

    segment: RoadSegment
    from_node_id: str
    to_node_id: str
    travel_minutes: Decimal
    risk_multiplier: Decimal


def _segment_risk_multiplier(
    segment: RoadSegment,
    config: RoutePenaltyConfig,
) -> Decimal:
    if segment.status == RoadStatus.HIGH_RISK:
        return config.high_risk_multiplier
    if segment.status == RoadStatus.CAUTION:
        return config.caution_multiplier
    return config.open_multiplier


def _segment_risk_points(segment: RoadSegment) -> Decimal:
    if segment.status == RoadStatus.HIGH_RISK:
        return Decimal("3.0")
    if segment.status == RoadStatus.CAUTION:
        return Decimal("1.0")
    return Decimal("0.0")


def _build_route_option(
    origin_node_id: str,
    destination_node_id: str,
    edges: list[_DirectedEdge],
    node_locations: dict[str, GeographicLocation],
    blocked_codes: list[str],
    is_alternative: bool = False,
) -> RouteOption:
    if not edges:
        origin_loc = node_locations[origin_node_id]
        return RouteOption(
            origin_node_id=origin_node_id,
            destination_node_id=destination_node_id,
            segment_ids=[],
            segment_codes=[],
            coordinates=[origin_loc],
            total_distance_km=Decimal("0.000"),
            estimated_travel_minutes=Decimal("0.0"),
            aggregate_risk_score=Decimal("0.0"),
            contains_high_risk=False,
            requires_flood_capable=False,
            risk_labels=[],
            segment_statuses=[],
            selection_reason="Origin and destination resolve to the same network node.",
        )

    coordinates: list[GeographicLocation] = [node_locations[edges[0].from_node_id]]
    total_distance = Decimal(0)
    total_minutes = Decimal(0)
    risk_points = Decimal(0)
    contains_high_risk = False
    requires_flood_capable = False
    caution_count = 0
    high_risk_count = 0
    segment_ids: list[UUID] = []
    segment_codes: list[str] = []
    segment_statuses: list[RoadStatus] = []

    for edge in edges:
        seg = edge.segment
        segment_ids.append(seg.id)
        segment_codes.append(seg.code)
        segment_statuses.append(seg.status)
        coordinates.append(node_locations[edge.to_node_id])
        total_distance += seg.distance_km
        total_minutes += edge.travel_minutes
        risk_points += _segment_risk_points(seg)
        if seg.status == RoadStatus.HIGH_RISK:
            contains_high_risk = True
            high_risk_count += 1
        elif seg.status == RoadStatus.CAUTION:
            caution_count += 1
        if seg.flood_prone and seg.status in {RoadStatus.CAUTION, RoadStatus.HIGH_RISK}:
            requires_flood_capable = True

    risk_labels: list[str] = []
    if contains_high_risk:
        risk_labels.append("CONTAINS_HIGH_RISK_ROAD")
    if caution_count > 0:
        risk_labels.append("CONTAINS_CAUTION_ROAD")
    if requires_flood_capable:
        risk_labels.append("FLOOD_CAPABLE_RECOMMENDED")
    if not risk_labels:
        risk_labels.append("NO_REPORTED_SEGMENT_HAZARDS")

    total_distance_q = total_distance.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    total_minutes_q = total_minutes.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    risk_score_q = risk_points.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

    role_label = "Alternative feasible route" if is_alternative else "Selected optimal feasible route"
    avoided_text = (
        f"excluding {len(blocked_codes)} blocked road(s) ({', '.join(blocked_codes)})"
        if blocked_codes
        else "with no blocked roads in network"
    )
    reason = (
        f"{role_label}: {total_distance_q} km (~{total_minutes_q} min) via "
        f"{' -> '.join(segment_codes)}, {avoided_text}; "
        f"{high_risk_count} high-risk and {caution_count} caution segment(s)."
    )

    return RouteOption(
        origin_node_id=origin_node_id,
        destination_node_id=destination_node_id,
        segment_ids=segment_ids,
        segment_codes=segment_codes,
        coordinates=coordinates,
        total_distance_km=total_distance_q,
        estimated_travel_minutes=total_minutes_q,
        aggregate_risk_score=risk_score_q,
        contains_high_risk=contains_high_risk,
        requires_flood_capable=requires_flood_capable,
        risk_labels=risk_labels,
        segment_statuses=segment_statuses,
        selection_reason=reason,
    )


def _astar_search(
    origin_node_id: str,
    destination_node_id: str,
    adjacency: dict[str, list[_DirectedEdge]],
    node_locations: dict[str, GeographicLocation],
    max_speed_kmh: Decimal,
    extra_penalties: dict[UUID, Decimal],
) -> list[_DirectedEdge] | None:
    """Run deterministic A* minimizing travel_minutes * risk_multiplier * extra_penalty."""
    goal_loc = node_locations[destination_node_id]

    def heuristic(node_id: str) -> float:
        dist_km = haversine_km(node_locations[node_id], goal_loc)
        return float((dist_km / max_speed_kmh) * Decimal(60))

    best_g: dict[str, float] = {origin_node_id: 0.0}
    came_from: dict[str, tuple[str, _DirectedEdge]] = {}
    # Heap entries: (f_score, g_score, hop_count, node_id)
    open_heap: list[tuple[float, float, int, str]] = [
        (heuristic(origin_node_id), 0.0, 0, origin_node_id)
    ]
    closed: set[str] = set()

    while open_heap:
        _, current_g, hops, current = heapq.heappop(open_heap)
        if current in closed:
            continue
        if current == destination_node_id:
            path: list[_DirectedEdge] = []
            cursor = current
            while cursor != origin_node_id:
                prev_node, edge = came_from[cursor]
                path.append(edge)
                cursor = prev_node
            path.reverse()
            return path

        closed.add(current)

        for edge in sorted(
            adjacency.get(current, []),
            key=lambda e: (e.to_node_id, e.segment.code),
        ):
            neighbor = edge.to_node_id
            if neighbor in closed:
                continue
            penalty = extra_penalties.get(edge.segment.id, Decimal(1))
            step_cost = float(edge.travel_minutes * edge.risk_multiplier * penalty)
            tentative_g = current_g + step_cost
            if tentative_g < best_g.get(neighbor, float("inf")):
                best_g[neighbor] = tentative_g
                came_from[neighbor] = (current, edge)
                f_score = tentative_g + heuristic(neighbor)
                heapq.heappush(open_heap, (f_score, tentative_g, hops + 1, neighbor))

    return None


def find_hazard_aware_routes(
    origin_node_id: str,
    destination_node_id: str,
    road_segments: Sequence[RoadSegment],
    *,
    exclude_high_risk: bool = False,
    penalty_config: RoutePenaltyConfig | None = None,
) -> RoutePlanResult:
    """Calculate the optimal feasible route and alternatives using A*.

    Explicitly excludes all blocked or verified-closed segments and applies
    multiplicative risk penalties to caution and high-risk segments.
    """
    config = penalty_config or RoutePenaltyConfig()
    node_locations: dict[str, GeographicLocation] = {}
    adjacency: dict[str, list[_DirectedEdge]] = defaultdict(list)
    blocked_codes: list[str] = []
    max_speed_kmh = Decimal(0)

    for seg in road_segments:
        node_locations.setdefault(seg.from_node_id, seg.from_location)
        node_locations.setdefault(seg.to_node_id, seg.to_location)

        if seg.status == RoadStatus.BLOCKED or seg.closure_verified:
            blocked_codes.append(seg.code)
            continue

        if exclude_high_risk and seg.status == RoadStatus.HIGH_RISK:
            continue

        max_speed_kmh = max(max_speed_kmh, seg.base_speed_kmh)

        travel_minutes = (seg.distance_km / seg.base_speed_kmh) * Decimal(60)
        multiplier = _segment_risk_multiplier(seg, config)
        adjacency[seg.from_node_id].append(
            _DirectedEdge(seg, seg.from_node_id, seg.to_node_id, travel_minutes, multiplier)
        )
        if seg.bidirectional:
            adjacency[seg.to_node_id].append(
                _DirectedEdge(seg, seg.to_node_id, seg.from_node_id, travel_minutes, multiplier)
            )

    blocked_codes.sort()

    if origin_node_id not in node_locations or destination_node_id not in node_locations:
        missing = [
            node
            for node in (origin_node_id, destination_node_id)
            if node not in node_locations
        ]
        reason = f"Unknown road network node(s): {', '.join(missing)}."
        return RoutePlanResult(
            origin_node_id=origin_node_id,
            destination_node_id=destination_node_id,
            feasible=False,
            blocked_roads_avoided=len(blocked_codes),
            blocked_segment_codes=blocked_codes,
            selection_reason="No route selected because network endpoints were not found.",
            failure_reason=reason,
        )

    if origin_node_id == destination_node_id:
        trivial = _build_route_option(
            origin_node_id,
            destination_node_id,
            [],
            node_locations,
            blocked_codes,
        )
        return RoutePlanResult(
            origin_node_id=origin_node_id,
            destination_node_id=destination_node_id,
            feasible=True,
            selected_route=trivial,
            blocked_roads_avoided=len(blocked_codes),
            blocked_segment_codes=blocked_codes,
            selection_reason=trivial.selection_reason,
        )

    if max_speed_kmh <= Decimal(0):
        return RoutePlanResult(
            origin_node_id=origin_node_id,
            destination_node_id=destination_node_id,
            feasible=False,
            blocked_roads_avoided=len(blocked_codes),
            blocked_segment_codes=blocked_codes,
            selection_reason="No feasible unblocked road segments exist in the network.",
            failure_reason="All road segments are blocked or excluded.",
        )

    primary_edges = _astar_search(
        origin_node_id,
        destination_node_id,
        adjacency,
        node_locations,
        max_speed_kmh,
        extra_penalties={},
    )
    if primary_edges is None:
        return RoutePlanResult(
            origin_node_id=origin_node_id,
            destination_node_id=destination_node_id,
            feasible=False,
            blocked_roads_avoided=len(blocked_codes),
            blocked_segment_codes=blocked_codes,
            selection_reason=(
                f"No feasible path between {origin_node_id} and {destination_node_id} "
                "without traversing blocked or excluded segments."
            ),
            failure_reason="Destination is unreachable via unblocked road segments.",
        )

    primary_option = _build_route_option(
        origin_node_id,
        destination_node_id,
        primary_edges,
        node_locations,
        blocked_codes,
        is_alternative=False,
    )

    # Discover distinct feasible alternative paths using edge overlap penalties
    seen_paths: set[tuple[UUID, ...]] = {tuple(primary_option.segment_ids)}
    alternatives: list[RouteOption] = []
    penalties: dict[UUID, Decimal] = defaultdict(lambda: Decimal(1))

    for edge in primary_edges:
        penalties[edge.segment.id] *= config.alternative_overlap_penalty

    for _ in range(config.max_alternatives * 2):
        if len(alternatives) >= config.max_alternatives:
            break
        candidate_edges = _astar_search(
            origin_node_id,
            destination_node_id,
            adjacency,
            node_locations,
            max_speed_kmh,
            extra_penalties=penalties,
        )
        if candidate_edges is None:
            break
        key = tuple(edge.segment.id for edge in candidate_edges)
        if key not in seen_paths:
            seen_paths.add(key)
            alternatives.append(
                _build_route_option(
                    origin_node_id,
                    destination_node_id,
                    candidate_edges,
                    node_locations,
                    blocked_codes,
                    is_alternative=True,
                )
            )
            for edge in candidate_edges:
                penalties[edge.segment.id] *= config.alternative_overlap_penalty
        else:
            # Escalate penalty on repeated path to encourage further divergence
            for edge in candidate_edges:
                penalties[edge.segment.id] *= config.alternative_overlap_penalty

    return RoutePlanResult(
        origin_node_id=origin_node_id,
        destination_node_id=destination_node_id,
        feasible=True,
        selected_route=primary_option,
        alternative_routes=alternatives,
        blocked_roads_avoided=len(blocked_codes),
        blocked_segment_codes=blocked_codes,
        selection_reason=primary_option.selection_reason,
    )

"""Deterministic seeded demonstration scenario for ResQSwarm.

All records produced here are explicitly labeled as DEMONSTRATION DATA using
fictional village and depot names for testing, routing, and multi-agent demos.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import NAMESPACE_DNS, UUID, uuid5

from app.models import (
    ActivityStatus,
    AgentActivity,
    AgentRole,
    DataSourceType,
    DeliveryItem,
    DeliveryOrder,
    DeliveryStatus,
    DisasterType,
    Emergency,
    EmergencyStatus,
    GeographicLocation,
    InventoryItem,
    InventoryStock,
    ItemCategory,
    ReliefRequest,
    ReliefRequestItem,
    ReliefRequestStatus,
    RoadSegment,
    RoadStatus,
    Supplier,
    SupplierStatus,
    UrgencyLevel,
    Vehicle,
    VehicleStatus,
    VehicleType,
)


def seed_uuid(key: str) -> UUID:
    """Generate a deterministic UUIDv5 for repeatable seed records."""
    return uuid5(NAMESPACE_DNS, f"resqswarm.demo.{key}")


SEED_TIMESTAMP = datetime(2026, 12, 8, 6, 0, 0, tzinfo=UTC)


@dataclass(frozen=True)
class SeedDataset:
    """Immutable bundle of all seeded demonstration entities."""

    emergencies: list[Emergency]
    relief_requests: list[ReliefRequest]
    suppliers: list[Supplier]
    items: list[InventoryItem]
    stocks: list[InventoryStock]
    vehicles: list[Vehicle]
    road_segments: list[RoadSegment]
    deliveries: list[DeliveryOrder]
    agent_activities: list[AgentActivity]


def build_seed_dataset() -> SeedDataset:
    """Construct an internally consistent fictional flood demonstration dataset."""
    # Fictional road network locations (Riverbend Valley synthetic coordinates)
    loc_north = GeographicLocation(
        latitude=14.4200,
        longitude=76.2200,
        name="Northridge Relief Depot",
        region="Northridge Highlands",
    )
    loc_west = GeographicLocation(
        latitude=14.2700,
        longitude=76.1200,
        name="Westgate Logistics Hub",
        region="Westgate Plains",
    )
    loc_south = GeographicLocation(
        latitude=14.1300,
        longitude=76.2700,
        name="Southbank Supply Yard",
        region="Southbank District",
    )
    loc_ridge_jct = GeographicLocation(
        latitude=14.3600,
        longitude=76.2600,
        name="North Ridge Junction",
        region="Riverbend Highlands",
    )
    loc_valley_jct = GeographicLocation(
        latitude=14.2500,
        longitude=76.2200,
        name="Riverbend Valley Junction",
        region="Riverbend Valley",
    )
    loc_alderbrook = GeographicLocation(
        latitude=14.2900,
        longitude=76.2700,
        name="Alderbrook Village",
        region="Riverbend Valley",
    )
    loc_pinehaven = GeographicLocation(
        latitude=14.3500,
        longitude=76.3400,
        name="Pinehaven Settlement",
        region="East Highlands",
    )
    loc_cedarford = GeographicLocation(
        latitude=14.2000,
        longitude=76.3300,
        name="Cedarford Crossing",
        region="Lower Riverbend",
    )

    # 1. Emergency Record
    emergency_id = seed_uuid("emergency.riverbend-flood")
    emergency = Emergency(
        id=emergency_id,
        title="DEMONSTRATION DATA: Riverbend Valley Monsoon Flood",
        disaster_type=DisasterType.FLOOD,
        severity=4,
        status=EmergencyStatus.ACTIVE,
        epicenter=loc_valley_jct,
        affected_radius_km=Decimal("18.5"),
        affected_locations=[loc_alderbrook, loc_pinehaven, loc_cedarford],
        description=(
            "DEMONSTRATION DATA: Simulated monsoon surge across the fictional Riverbend Valley "
            "affecting Alderbrook Village, Pinehaven Settlement, and Cedarford Crossing."
        ),
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        reported_at=SEED_TIMESTAMP,
        updated_at=SEED_TIMESTAMP,
    )

    # 2. Inventory Item Catalog (Drinking Water, Food Kits, First-Aid Kits, Blankets)
    item_water = InventoryItem(
        id=seed_uuid("item.water-10l"),
        sku="WATER-10L",
        name="Drinking Water Pack (10L)",
        category=ItemCategory.WATER,
        unit="pack",
        unit_weight_kg=Decimal("10.50"),
        unit_volume_m3=Decimal("0.012"),
        description="Potable emergency drinking water jerrycan pack (10 liters).",
    )
    item_food = InventoryItem(
        id=seed_uuid("item.food-kit"),
        sku="FOOD-KIT",
        name="Family Emergency Food Kit",
        category=ItemCategory.FOOD,
        unit="kit",
        unit_weight_kg=Decimal("8.00"),
        unit_volume_m3=Decimal("0.025"),
        description="72-hour non-perishable family ration box.",
    )
    item_medical = InventoryItem(
        id=seed_uuid("item.med-kit"),
        sku="MED-KIT",
        name="Trauma & First-Aid Kit",
        category=ItemCategory.MEDICAL,
        unit="kit",
        unit_weight_kg=Decimal("2.50"),
        unit_volume_m3=Decimal("0.010"),
        description="Waterproof emergency triage and first-aid medical kit.",
    )
    item_blanket = InventoryItem(
        id=seed_uuid("item.blanket-th"),
        sku="BLANKET-TH",
        name="Thermal Relief Blanket Pack",
        category=ItemCategory.SHELTER,
        unit="pack",
        unit_weight_kg=Decimal("4.00"),
        unit_volume_m3=Decimal("0.030"),
        description="Bundle of 5 insulated emergency thermal blankets.",
    )
    items = [item_water, item_food, item_medical, item_blanket]

    # 3. Three Regional Suppliers
    sup_north = Supplier(
        id=seed_uuid("supplier.northridge"),
        name="DEMONSTRATION DATA: Northridge Relief Depot",
        region="Northridge Highlands",
        location=loc_north,
        node_id="S-NORTH",
        status=SupplierStatus.OPERATIONAL,
        contact_code="DEPOT-NORTH-01",
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        updated_at=SEED_TIMESTAMP,
    )
    sup_west = Supplier(
        id=seed_uuid("supplier.westgate"),
        name="DEMONSTRATION DATA: Westgate Logistics Hub",
        region="Westgate Plains",
        location=loc_west,
        node_id="S-WEST",
        status=SupplierStatus.OPERATIONAL,
        contact_code="DEPOT-WEST-02",
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        updated_at=SEED_TIMESTAMP,
    )
    sup_south = Supplier(
        id=seed_uuid("supplier.southbank"),
        name="DEMONSTRATION DATA: Southbank Supply Yard",
        region="Southbank District",
        location=loc_south,
        node_id="S-SOUTH",
        status=SupplierStatus.LIMITED,
        contact_code="DEPOT-SOUTH-03",
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        updated_at=SEED_TIMESTAMP,
    )
    suppliers = [sup_north, sup_west, sup_south]

    # 4. Supplier Inventory Stock
    stock_matrix = [
        (sup_north.id, item_water, 120, 10, "north.water"),
        (sup_north.id, item_food, 90, 10, "north.food"),
        (sup_north.id, item_medical, 60, 5, "north.med"),
        (sup_north.id, item_blanket, 75, 5, "north.blanket"),
        (sup_west.id, item_water, 100, 10, "west.water"),
        (sup_west.id, item_food, 80, 10, "west.food"),
        (sup_west.id, item_medical, 45, 5, "west.med"),
        (sup_west.id, item_blanket, 50, 5, "west.blanket"),
        (sup_south.id, item_water, 25, 5, "south.water"),
        (sup_south.id, item_food, 55, 5, "south.food"),
        (sup_south.id, item_medical, 30, 5, "south.med"),
        (sup_south.id, item_blanket, 70, 5, "south.blanket"),
    ]
    stocks = [
        InventoryStock(
            id=seed_uuid(f"stock.{key}"),
            supplier_id=supplier_id,
            item_id=item.id,
            sku=item.sku,
            quantity_available=qty,
            quantity_reserved=0,
            safety_buffer=buf,
            is_demonstration=True,
            updated_at=SEED_TIMESTAMP,
        )
        for supplier_id, item, qty, buf, key in stock_matrix
    ]

    # 5. Three Relief Requests (Critical, High, Medium priorities)
    req_alderbrook = ReliefRequest(
        id=seed_uuid("request.alderbrook"),
        emergency_id=emergency_id,
        requester_name="Alderbrook Shelter Coordinator (Demo)",
        destination_name="Alderbrook Village",
        destination=loc_alderbrook,
        destination_node_id="V-ALDER",
        urgency=UrgencyLevel.CRITICAL,
        items=[
            ReliefRequestItem(item_id=item_water.id, sku=item_water.sku, quantity=40),
            ReliefRequestItem(item_id=item_medical.id, sku=item_medical.sku, quantity=20),
            ReliefRequestItem(item_id=item_food.id, sku=item_food.sku, quantity=25),
        ],
        notes="DEMONSTRATION DATA: Low bridge access reported submerged; highland bypass required.",
        status=ReliefRequestStatus.PENDING,
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        created_at=SEED_TIMESTAMP,
        updated_at=SEED_TIMESTAMP,
    )
    req_cedarford = ReliefRequest(
        id=seed_uuid("request.cedarford"),
        emergency_id=emergency_id,
        requester_name="Cedarford Community Clinic (Demo)",
        destination_name="Cedarford Crossing",
        destination=loc_cedarford,
        destination_node_id="V-CEDAR",
        urgency=UrgencyLevel.HIGH,
        items=[
            ReliefRequestItem(item_id=item_water.id, sku=item_water.sku, quantity=30),
            ReliefRequestItem(item_id=item_blanket.id, sku=item_blanket.sku, quantity=25),
            ReliefRequestItem(item_id=item_food.id, sku=item_food.sku, quantity=20),
        ],
        notes="DEMONSTRATION DATA: East weir causeway closed; requires highland detour.",
        status=ReliefRequestStatus.PENDING,
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        created_at=SEED_TIMESTAMP,
        updated_at=SEED_TIMESTAMP,
    )
    req_pinehaven = ReliefRequest(
        id=seed_uuid("request.pinehaven"),
        emergency_id=emergency_id,
        requester_name="Pinehaven Relief Post (Demo)",
        destination_name="Pinehaven Settlement",
        destination=loc_pinehaven,
        destination_node_id="V-PINE",
        urgency=UrgencyLevel.MEDIUM,
        items=[
            ReliefRequestItem(item_id=item_food.id, sku=item_food.sku, quantity=15),
            ReliefRequestItem(item_id=item_blanket.id, sku=item_blanket.sku, quantity=15),
            ReliefRequestItem(item_id=item_medical.id, sku=item_medical.sku, quantity=10),
        ],
        notes="DEMONSTRATION DATA: Baseline highland relief dispatch already completed.",
        status=ReliefRequestStatus.DELIVERED,
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        created_at=SEED_TIMESTAMP,
        updated_at=SEED_TIMESTAMP,
    )
    relief_requests = [req_alderbrook, req_cedarford, req_pinehaven]

    # 6. Three Vehicles (2 available, 1 unavailable in maintenance)
    veh_4x4 = Vehicle(
        id=seed_uuid("vehicle.resq-4x4-01"),
        callsign="RESQ-4X4-01",
        vehicle_type=VehicleType.FOUR_BY_FOUR_TRUCK,
        status=VehicleStatus.AVAILABLE,
        current_location=loc_north,
        current_node_id="S-NORTH",
        home_region="Northridge Highlands",
        max_weight_kg=Decimal("2500.00"),
        max_volume_m3=Decimal("12.000"),
        flood_capable=True,
        assigned_delivery_id=None,
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        updated_at=SEED_TIMESTAMP,
    )
    veh_van = Vehicle(
        id=seed_uuid("vehicle.resq-van-02"),
        callsign="RESQ-VAN-02",
        vehicle_type=VehicleType.CARGO_VAN,
        status=VehicleStatus.AVAILABLE,
        current_location=loc_west,
        current_node_id="S-WEST",
        home_region="Westgate Plains",
        max_weight_kg=Decimal("1500.00"),
        max_volume_m3=Decimal("9.000"),
        flood_capable=False,
        assigned_delivery_id=None,
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        updated_at=SEED_TIMESTAMP,
    )
    veh_heavy_maint = Vehicle(
        id=seed_uuid("vehicle.resq-trk-03"),
        callsign="RESQ-TRK-03",
        vehicle_type=VehicleType.HEAVY_TRUCK,
        status=VehicleStatus.MAINTENANCE,
        current_location=loc_south,
        current_node_id="S-SOUTH",
        home_region="Southbank District",
        max_weight_kg=Decimal("5000.00"),
        max_volume_m3=Decimal("24.000"),
        flood_capable=False,
        assigned_delivery_id=None,
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        updated_at=SEED_TIMESTAMP,
    )
    vehicles = [veh_4x4, veh_van, veh_heavy_maint]

    # 7. Road Network (Multiple routes, explicit blocked & high-risk segments)
    road_specs = [
        ("RS-01", "Highland Trunk Road", "S-NORTH", "J-RIDGE", loc_north, loc_ridge_jct, "8.2", "60", False, RoadStatus.OPEN, False, None, DataSourceType.SIMULATED_DEMO_DATA),
        ("RS-02", "Westgate Foothill Link", "S-WEST", "J-RIDGE", loc_west, loc_ridge_jct, "17.5", "50", False, RoadStatus.CAUTION, False, "Heavy surface runoff advisory (demo)", DataSourceType.OPERATOR_REPORTED_HAZARD),
        ("RS-03", "Riverbend Valley Road", "S-WEST", "J-VALLEY", loc_west, loc_valley_jct, "11.4", "45", True, RoadStatus.HIGH_RISK, False, "Rising water levels along valley embankment (demo)", DataSourceType.WEATHER_DERIVED_RISK),
        ("RS-04", "Alderbrook Low Bridge", "J-VALLEY", "V-ALDER", loc_valley_jct, loc_alderbrook, "6.8", "40", True, RoadStatus.BLOCKED, True, "Bridge deck submerged - verified closure (demo)", DataSourceType.VERIFIED_ROAD_CLOSURE),
        ("RS-05", "Alderbrook Ridge Bypass", "J-RIDGE", "V-ALDER", loc_ridge_jct, loc_alderbrook, "9.1", "50", False, RoadStatus.OPEN, False, None, DataSourceType.SIMULATED_DEMO_DATA),
        ("RS-06", "Pinehaven Crest Highway", "J-RIDGE", "V-PINE", loc_ridge_jct, loc_pinehaven, "9.5", "55", False, RoadStatus.OPEN, False, None, DataSourceType.SIMULATED_DEMO_DATA),
        ("RS-07", "South Gorge Crossing", "J-VALLEY", "V-CEDAR", loc_valley_jct, loc_cedarford, "13.2", "40", True, RoadStatus.HIGH_RISK, False, "Flash-flood debris risk on gorge approach (demo)", DataSourceType.OPERATOR_REPORTED_HAZARD),
        ("RS-08", "East Highland Road", "V-PINE", "V-CEDAR", loc_pinehaven, loc_cedarford, "17.0", "50", False, RoadStatus.OPEN, False, None, DataSourceType.SIMULATED_DEMO_DATA),
        ("RS-09", "East Weir Causeway", "S-SOUTH", "V-CEDAR", loc_south, loc_cedarford, "10.2", "45", True, RoadStatus.BLOCKED, True, "Causeway washed out - verified closure (demo)", DataSourceType.VERIFIED_ROAD_CLOSURE),
        ("RS-10", "Southbank Approach", "S-SOUTH", "J-VALLEY", loc_south, loc_valley_jct, "14.6", "50", False, RoadStatus.CAUTION, False, "Minor shoulder pooling reported (demo)", DataSourceType.OPERATOR_REPORTED_HAZARD),
        ("RS-11", "Outer Perimeter Highway", "S-NORTH", "S-WEST", loc_north, loc_west, "20.4", "65", False, RoadStatus.OPEN, False, None, DataSourceType.SIMULATED_DEMO_DATA),
        ("RS-12", "Mid-Slope Connector", "V-ALDER", "V-PINE", loc_alderbrook, loc_pinehaven, "10.0", "45", False, RoadStatus.OPEN, False, None, DataSourceType.SIMULATED_DEMO_DATA),
    ]
    road_segments = [
        RoadSegment(
            id=seed_uuid(f"road.{code}"),
            code=code,
            name=name,
            from_node_id=from_node,
            to_node_id=to_node,
            from_location=from_loc,
            to_location=to_loc,
            distance_km=Decimal(dist),
            base_speed_kmh=Decimal(speed),
            flood_prone=flood_prone,
            status=status,
            closure_verified=closure_verified,
            hazard_reason=reason,
            bidirectional=True,
            is_demonstration=True,
            provenance=provenance,
            updated_at=SEED_TIMESTAMP,
        )
        for (
            code,
            name,
            from_node,
            to_node,
            from_loc,
            to_loc,
            dist,
            speed,
            flood_prone,
            status,
            closure_verified,
            reason,
            provenance,
        ) in road_specs
    ]

    # 8. Baseline Completed Demonstration Delivery Order (Pinehaven)
    baseline_delivery = DeliveryOrder(
        id=seed_uuid("delivery.pinehaven-baseline"),
        request_id=req_pinehaven.id,
        emergency_id=emergency_id,
        supplier_id=sup_north.id,
        vehicle_id=veh_4x4.id,
        items=[
            DeliveryItem(
                item_id=item_food.id,
                sku=item_food.sku,
                name=item_food.name,
                quantity=15,
                total_weight_kg=Decimal("120.00"),
                total_volume_m3=Decimal("0.375"),
            ),
            DeliveryItem(
                item_id=item_blanket.id,
                sku=item_blanket.sku,
                name=item_blanket.name,
                quantity=15,
                total_weight_kg=Decimal("60.00"),
                total_volume_m3=Decimal("0.450"),
            ),
            DeliveryItem(
                item_id=item_medical.id,
                sku=item_medical.sku,
                name=item_medical.name,
                quantity=10,
                total_weight_kg=Decimal("25.00"),
                total_volume_m3=Decimal("0.100"),
            ),
        ],
        route_segment_ids=[seed_uuid("road.RS-01"), seed_uuid("road.RS-06")],
        total_distance_km=Decimal("17.7"),
        estimated_minutes=Decimal("18.6"),
        status=DeliveryStatus.DELIVERED,
        progress_pct=Decimal("100.0"),
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
        created_at=SEED_TIMESTAMP,
        updated_at=SEED_TIMESTAMP,
    )

    # 9. Initial Demonstration Agent Activity Record
    baseline_run_id = seed_uuid("run.baseline-pinehaven")
    baseline_activity = AgentActivity(
        id=seed_uuid("activity.baseline-pinehaven"),
        run_id=baseline_run_id,
        emergency_id=emergency_id,
        request_id=req_pinehaven.id,
        agent_role=AgentRole.CENTRAL_ORCHESTRATOR,
        action="baseline_demo_seeded",
        decision_summary=(
            "DEMONSTRATION DATA: Initialized Riverbend Valley scenario with 1 completed baseline "
            "delivery to Pinehaven Settlement and 2 pending high-priority relief requests."
        ),
        status=ActivityStatus.COMPLETED,
        provenance_tags=[DataSourceType.SIMULATED_DEMO_DATA],
        details={"delivery_id": str(baseline_delivery.id), "pending_requests": 2},
        is_demonstration=True,
        created_at=SEED_TIMESTAMP,
    )

    return SeedDataset(
        emergencies=[emergency],
        relief_requests=relief_requests,
        suppliers=suppliers,
        items=items,
        stocks=stocks,
        vehicles=vehicles,
        road_segments=road_segments,
        deliveries=[baseline_delivery],
        agent_activities=[baseline_activity],
    )

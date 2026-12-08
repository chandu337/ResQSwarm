"""Repository container factory and idempotent demonstration seed loader."""

from app.repositories.base import RepositoryContainer
from app.repositories.memory import (
    InMemoryAgentActivityRepository,
    InMemoryCoordinationRepository,
    InMemoryDeliveryRepository,
    InMemoryEmergencyRepository,
    InMemoryInventoryRepository,
    InMemoryRoadRepository,
    InMemorySupplierRepository,
    InMemoryVehicleRepository,
)
from app.repositories.seed_data import build_seed_dataset


def create_in_memory_repositories() -> RepositoryContainer:
    """Create a fresh, empty set of isolated in-memory repositories."""
    return RepositoryContainer(
        emergencies=InMemoryEmergencyRepository(),
        suppliers=InMemorySupplierRepository(),
        inventory=InMemoryInventoryRepository(),
        vehicles=InMemoryVehicleRepository(),
        roads=InMemoryRoadRepository(),
        deliveries=InMemoryDeliveryRepository(),
        agent_activities=InMemoryAgentActivityRepository(),
        coordination=InMemoryCoordinationRepository(),
    )


def seed_repositories(repositories: RepositoryContainer) -> dict[str, int]:
    """Idempotently populate repositories with demonstration seed records.

    Repeated calls skip already-existing IDs so no duplicate records are created.
    """
    dataset = build_seed_dataset()
    inserted_counts = {
        "emergencies": 0,
        "relief_requests": 0,
        "suppliers": 0,
        "items": 0,
        "stocks": 0,
        "vehicles": 0,
        "road_segments": 0,
        "deliveries": 0,
        "agent_activities": 0,
    }

    for emergency in dataset.emergencies:
        if repositories.emergencies.get_emergency(emergency.id) is None:
            repositories.emergencies.create_emergency(emergency)
            inserted_counts["emergencies"] += 1

    for relief_request in dataset.relief_requests:
        if repositories.emergencies.get_relief_request(relief_request.id) is None:
            repositories.emergencies.create_relief_request(relief_request)
            inserted_counts["relief_requests"] += 1

    for supplier in dataset.suppliers:
        if repositories.suppliers.get_supplier(supplier.id) is None:
            repositories.suppliers.create_supplier(supplier)
            inserted_counts["suppliers"] += 1

    for item in dataset.items:
        if repositories.inventory.get_item(item.id) is None:
            repositories.inventory.create_item(item)
            inserted_counts["items"] += 1

    for stock in dataset.stocks:
        if repositories.inventory.get_stock(stock.id) is None:
            repositories.inventory.upsert_stock(stock)
            inserted_counts["stocks"] += 1

    for vehicle in dataset.vehicles:
        if repositories.vehicles.get_vehicle(vehicle.id) is None:
            repositories.vehicles.create_vehicle(vehicle)
            inserted_counts["vehicles"] += 1

    for segment in dataset.road_segments:
        if repositories.roads.get_segment(segment.id) is None:
            repositories.roads.create_segment(segment)
            inserted_counts["road_segments"] += 1

    for delivery in dataset.deliveries:
        if repositories.deliveries.get_delivery(delivery.id) is None:
            repositories.deliveries.create_delivery(delivery)
            inserted_counts["deliveries"] += 1

    for activity in dataset.agent_activities:
        if repositories.agent_activities.get_activity(activity.id) is None:
            repositories.agent_activities.create_activity(activity)
            inserted_counts["agent_activities"] += 1

    return inserted_counts


def create_seeded_repositories() -> RepositoryContainer:
    """Create isolated in-memory repositories pre-populated with demonstration data."""
    repositories = create_in_memory_repositories()
    seed_repositories(repositories)
    return repositories

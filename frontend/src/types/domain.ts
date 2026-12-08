/** TypeScript interfaces mirroring backend Pydantic v2 domain models. */

export type DataSourceType =
  | "simulated_demo_data"
  | "operator_reported_hazard"
  | "verified_road_closure"
  | "weather_derived_risk"
  | "actual_weather_observation"
  | "weather_forecast";

export type DisasterType = "flood" | "storm" | "landslide" | "supply_disruption";
export type EmergencyStatus = "active" | "monitoring" | "resolved";
export type UrgencyLevel = "critical" | "high" | "medium" | "low";
export type ReliefRequestStatus =
  | "pending"
  | "coordinating"
  | "allocated"
  | "in_transit"
  | "delivered"
  | "blocked";

export type ItemCategory = "water" | "food" | "medical" | "shelter";
export type SupplierStatus = "operational" | "limited" | "closed";
export type VehicleType = "4x4_truck" | "cargo_van" | "heavy_truck" | "utility_boat";
export type VehicleStatus = "available" | "assigned" | "en_route" | "delayed" | "maintenance";
export type RoadStatus = "open" | "caution" | "high_risk" | "blocked";
export type DeliveryStatus = "scheduled" | "en_route" | "delayed" | "delivered" | "cancelled";

export type AgentRole =
  | "disaster_monitoring"
  | "supply_inventory"
  | "route_optimisation"
  | "fleet_management"
  | "relief_coordination"
  | "tracking_reporting"
  | "central_orchestrator";

export type ActivityStatus = "started" | "completed" | "warning" | "blocked" | "failed";

export type WorkflowState =
  | "created"
  | "monitoring"
  | "planning"
  | "validating"
  | "reserving"
  | "dispatching"
  | "completed"
  | "compensating"
  | "compensated"
  | "failed";

export type DeliveryTrackingStage =
  | "planned"
  | "order_created"
  | "vehicle_dispatched"
  | "in_transit"
  | "completed"
  | "failed";

export interface GeographicLocation {
  latitude: number;
  longitude: number;
  name?: string | null;
  region?: string | null;
}

export interface Emergency {
  id: string;
  title: string;
  disaster_type: DisasterType;
  severity: number;
  status: EmergencyStatus;
  epicenter: GeographicLocation;
  affected_radius_km: string;
  affected_locations: GeographicLocation[];
  description: string;
  is_demonstration: boolean;
  provenance: DataSourceType;
  reported_at: string;
  updated_at: string;
}

export interface ReliefRequestItem {
  item_id: string;
  sku: string;
  quantity: number;
}

export interface ReliefRequest {
  id: string;
  emergency_id: string;
  requester_name: string;
  destination_name: string;
  destination: GeographicLocation;
  destination_node_id: string;
  urgency: UrgencyLevel;
  items: ReliefRequestItem[];
  notes: string;
  status: ReliefRequestStatus;
  is_demonstration: boolean;
  provenance: DataSourceType;
  created_at: string;
  updated_at: string;
}

export interface Supplier {
  id: string;
  name: string;
  region: string;
  location: GeographicLocation;
  node_id: string;
  status: SupplierStatus;
  contact_code: string;
  is_demonstration: boolean;
  provenance: DataSourceType;
  updated_at: string;
}

export interface InventoryItem {
  id: string;
  sku: string;
  name: string;
  category: ItemCategory;
  unit: string;
  unit_weight_kg: string;
  unit_volume_m3: string;
  description: string;
}

export interface InventoryStock {
  id: string;
  supplier_id: string;
  item_id: string;
  sku: string;
  quantity_available: number;
  quantity_reserved: number;
  safety_buffer: number;
  is_demonstration: boolean;
  updated_at: string;
}

export interface Vehicle {
  id: string;
  callsign: string;
  vehicle_type: VehicleType;
  status: VehicleStatus;
  current_location: GeographicLocation;
  current_node_id: string;
  home_region: string;
  max_weight_kg: string;
  max_volume_m3: string;
  flood_capable: boolean;
  assigned_delivery_id: string | null;
  is_demonstration: boolean;
  provenance: DataSourceType;
  updated_at: string;
}

export interface RoadSegment {
  id: string;
  code: string;
  name: string;
  from_node_id: string;
  to_node_id: string;
  from_location: GeographicLocation;
  to_location: GeographicLocation;
  distance_km: string;
  base_speed_kmh: string;
  flood_prone: boolean;
  status: RoadStatus;
  closure_verified: boolean;
  hazard_reason: string | null;
  bidirectional: boolean;
  is_demonstration: boolean;
  provenance: DataSourceType;
  updated_at: string;
}

export interface DeliveryItem {
  item_id: string;
  sku: string;
  name: string;
  quantity: number;
  total_weight_kg: string;
  total_volume_m3: string;
}

export interface DeliveryOrder {
  id: string;
  request_id: string;
  emergency_id: string;
  supplier_id: string;
  vehicle_id: string;
  items: DeliveryItem[];
  route_segment_ids: string[];
  total_distance_km: string;
  estimated_minutes: string;
  status: DeliveryStatus;
  progress_pct: string;
  safety_disclaimer: string;
  is_demonstration: boolean;
  provenance: DataSourceType;
  created_at: string;
  updated_at: string;
}

export interface AgentActivity {
  id: string;
  run_id: string;
  emergency_id: string | null;
  request_id: string | null;
  agent_id: string;
  agent_name: string;
  agent_role: AgentRole;
  sequence: number;
  action: string;
  input_summary: string;
  output_summary: string;
  decision_summary: string;
  status: ActivityStatus;
  error_message: string | null;
  used_external_ai: boolean;
  started_at: string;
  completed_at: string;
  duration_ms: number;
  provenance_tags: DataSourceType[];
  details: Record<string, unknown>;
  is_demonstration: boolean;
  created_at: string;
}

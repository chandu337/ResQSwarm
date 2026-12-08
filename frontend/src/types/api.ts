/** TypeScript interfaces mirroring FastAPI request and response DTOs. */

import type {
  AgentActivity,
  AgentRole,
  DataSourceType,
  DeliveryItem,
  DeliveryOrder,
  DeliveryTrackingStage,
  Emergency,
  GeographicLocation,
  InventoryItem,
  InventoryStock,
  ReliefRequest,
  RoadSegment,
  RoadStatus,
  Supplier,
  UrgencyLevel,
  Vehicle,
  VehicleType,
  WorkflowState,
} from "./domain";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  app_mode: "demonstration" | "production" | string;
}

export interface InventoryCatalogResponse {
  items: InventoryItem[];
  stocks: InventoryStock[];
}

export interface PublicDemoSnapshotResponse {
  scenario_name: string;
  read_only: boolean;
  health: HealthResponse;
  emergencies: Emergency[];
  relief_requests: ReliefRequest[];
  suppliers: Supplier[];
  inventory: InventoryCatalogResponse;
  vehicles: Vehicle[];
  roads: RoadSegment[];
  deliveries: DeliveryOrder[];
  agent_activities: AgentActivity[];
  agent_descriptors: AgentDescriptor[];
}

export interface CreateReliefRequestItemInput {
  sku: string;
  quantity: number;
}

export interface CreateReliefRequestInput {
  emergency_id: string;
  requester_name: string;
  destination_name: string;
  destination: GeographicLocation;
  destination_node_id: string;
  urgency: UrgencyLevel;
  items: CreateReliefRequestItemInput[];
  notes: string;
}

export interface AgentDescriptor {
  agent_id: string;
  agent_name: string;
  agent_role: AgentRole;
  description: string;
  input_contract: string;
  output_contract: string;
}

export interface WeatherObservation {
  temperature_c: string | null;
  precipitation_mm: string | null;
  rain_mm: string | null;
  wind_speed_kmh: string | null;
  weather_code: number | null;
  observed_at: string | null;
  provenance: DataSourceType;
}

export interface WeatherSnapshot {
  latitude: number;
  longitude: number;
  region_name: string;
  observation: WeatherObservation;
  is_fallback: boolean;
  cache_hit: boolean;
  source_label: string;
  fetched_at: string;
}

export interface WeatherRiskAssessment {
  region_name: string;
  risk_level: "low" | "moderate" | "high" | "unknown";
  risk_score: string;
  contributing_factors: string[];
  forecast_peak_rain_mm: string | null;
  provenance: DataSourceType;
  is_verified_flood_detection: false;
  is_verified_road_closure: false;
  advisory_note: string;
}

export interface RoadHazardNotice {
  segment_id: string;
  code: string;
  name: string;
  status: RoadStatus;
  closure_verified: boolean;
  reason: string | null;
  provenance: DataSourceType;
}

export interface DisasterAssessment {
  emergency_id: string;
  emergency_title: string;
  severity: number;
  weather_snapshot: WeatherSnapshot;
  weather_risk: WeatherRiskAssessment;
  data_provenance: DataSourceType[];
  known_road_hazards: RoadHazardNotice[];
  blocked_segment_codes: string[];
  warnings: string[];
  operational_precautions: string[];
  summary: string;
}

export interface RouteOption {
  origin_node_id: string;
  destination_node_id: string;
  segment_ids: string[];
  segment_codes: string[];
  coordinates: GeographicLocation[];
  total_distance_km: string;
  estimated_travel_minutes: string;
  aggregate_risk_score: string;
  contains_high_risk: boolean;
  requires_flood_capable: boolean;
  risk_labels: string[];
  segment_statuses: RoadStatus[];
  selection_reason: string;
}

export interface RoutePlanResult {
  origin_node_id: string;
  destination_node_id: string;
  feasible: boolean;
  selected_route: RouteOption | null;
  alternative_routes: RouteOption[];
  blocked_roads_avoided: number;
  blocked_segment_codes: string[];
  safety_disclaimer: string;
  selection_reason: string;
  failure_reason: string | null;
}

export interface RoutingAssessment {
  origin_node_id: string;
  destination_node_id: string;
  feasible: boolean;
  route_plan: RoutePlanResult;
  selected_route: RouteOption | null;
  alternative_routes: RouteOption[];
  distance_km: string | null;
  estimated_travel_minutes: string | null;
  risk_level: "low" | "caution" | "high" | "infeasible";
  requires_flood_capable: boolean;
  blocked_roads_avoided: number;
  safety_disclaimer: string;
}

export interface VehicleCandidateEvaluation {
  vehicle_id: string;
  callsign: string;
  vehicle_type: VehicleType;
  current_node_id: string;
  eligible: boolean;
  dispatch_distance_km: string;
  weight_utilization_pct: string;
  volume_utilization_pct: string;
  flood_capable: boolean;
  rejection_reasons: string[];
  rank_score: string | null;
}

export interface FleetAssessment {
  feasible: boolean;
  selected_vehicle_id: string | null;
  selected_callsign: string | null;
  capacity_utilization_pct: string | null;
  summary: string;
}

export interface SupplyAssessment {
  request_id: string;
  selected_supplier_id: string | null;
  selected_supplier_name: string | null;
  selected_supplier_node_id: string | null;
  allocated_weight_kg: string;
  allocated_volume_m3: string;
  feasible: boolean;
  summary: string;
}

export interface CoordinatedReliefPlan {
  request_id: string;
  emergency_id: string;
  executable: boolean;
  conflicts: string[];
  missing_information: string[];
  primary_supplier_id: string | null;
  selected_vehicle_id: string | null;
  selected_route: RouteOption | null;
  delivery_items: DeliveryItem[];
  rationale: string;
}

export interface TrackingSummary {
  run_id: string;
  delivery_id: string | null;
  tracking_stage: DeliveryTrackingStage;
  workflow_state: WorkflowState;
  incomplete_or_failed: boolean;
  operational_summary: string;
}

export interface CoordinationRunResult {
  run_id: string;
  idempotency_key: string;
  request_id: string;
  emergency_id: string;
  workflow_state: WorkflowState;
  state_history: WorkflowState[];
  success: boolean;
  reused_from_idempotency: boolean;
  monitoring: DisasterAssessment | null;
  supply: SupplyAssessment | null;
  routing: RoutingAssessment | null;
  fleet: FleetAssessment | null;
  coordination_plan: CoordinatedReliefPlan | null;
  delivery_order: DeliveryOrder | null;
  tracking_summary: TrackingSummary | null;
  compensation_performed: boolean;
  compensation_succeeded: boolean | null;
  failure_reason: string | null;
  traces: AgentActivity[];
  created_at: string;
  completed_at: string;
}

export interface DeliveryTrackingUpdateRequest {
  target_stage: DeliveryTrackingStage;
  verified_completion: boolean;
  reason?: string;
}

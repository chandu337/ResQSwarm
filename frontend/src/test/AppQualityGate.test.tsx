import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";

vi.mock("../lib/firebase", () => ({
  getFirebaseAuthInstance: () => ({ currentUser: { uid: "op-1" } }),
  isFirebaseConfigured: () => true,
  readFirebaseConfig: () => ({
    apiKey: "demo",
    authDomain: "resqswarm.firebaseapp.com",
    projectId: "resqswarm",
    storageBucket: "",
    messagingSenderId: "",
    appId: "1:123:web:abc",
  }),
}));

vi.mock("firebase/auth", () => ({
  browserLocalPersistence: {},
  getAuth: vi.fn(),
  setPersistence: vi.fn().mockResolvedValue(undefined),
  onAuthStateChanged: (_auth: unknown, onNext: (user: unknown) => void) => {
    onNext({
      uid: "op-uid-1",
      email: "dispatcher@resqswarm.org",
      displayName: "Dispatcher",
      emailVerified: true,
      getIdToken: vi.fn().mockResolvedValue("test-firebase-id-token"),
    });
    return () => {};
  },
  signInWithEmailAndPassword: vi.fn(),
  signOut: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("react-leaflet", () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-leaflet-map">{children}</div>
  ),
  TileLayer: () => <div data-testid="mock-tile-layer" />,
  Polyline: ({ children }: { children?: React.ReactNode }) => <div>{children}</div>,
  CircleMarker: ({ children }: { children?: React.ReactNode }) => <div>{children}</div>,
  Popup: ({ children }: { children?: React.ReactNode }) => <div>{children}</div>,
  useMap: () => ({ fitBounds: vi.fn() }),
}));

const EM_ID = "249c3638-600d-568b-aae2-d5ef905373b8";
const REQ_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
const SUP_ID = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";
const ITEM_ID = "cccccccc-cccc-cccc-cccc-cccccccccccc";
const VEH_ID = "dddddddd-dddd-dddd-dddd-dddddddddddd";
const RUN_ID = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee";
const DEL_ID = "ffffffff-ffff-ffff-ffff-ffffffffffff";

describe("ResQSwarm Quality Gate KPI, Weather Cache & Delivery Lifecycle", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("computes Total Inventory = available + reserved dynamically, surfaces cached weather, and distinguishes run vs delivery completion", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/health")) {
        return new Response(
          JSON.stringify({
            status: "operational",
            service: "ResQSwarm API",
            version: "0.1.0",
            app_mode: "demonstration",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/emergencies")) {
        return new Response(
          JSON.stringify([
            {
              id: EM_ID,
              title: "DEMONSTRATION DATA: Flood",
              disaster_type: "flood",
              severity: 4,
              status: "active",
              epicenter: { latitude: 14.25, longitude: 76.22, name: "Riverbend" },
              affected_radius_km: "18.5",
              affected_locations: [
                { latitude: 14.29, longitude: 76.27, name: "Alderbrook Village" },
              ],
              description: "Demo",
              is_demonstration: true,
              provenance: "simulated_demo_data",
              reported_at: "2026-12-08T06:00:00Z",
              updated_at: "2026-12-08T06:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/relief-requests")) {
        return new Response(
          JSON.stringify([
            {
              id: REQ_ID,
              emergency_id: EM_ID,
              requester_name: "Clinic",
              destination_name: "Cedarford Crossing",
              destination: { latitude: 14.2, longitude: 76.33 },
              destination_node_id: "V-CEDAR",
              urgency: "high",
              items: [{ item_id: ITEM_ID, sku: "WATER-10L", quantity: 25 }],
              notes: "Demo",
              status: "pending",
              is_demonstration: true,
              provenance: "simulated_demo_data",
              created_at: "2026-12-08T06:00:00Z",
              updated_at: "2026-12-08T06:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/suppliers")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith("/api/v1/inventory")) {
        // Non-800 dynamic values (50 available + 25 reserved = 75 total)
        return new Response(
          JSON.stringify({
            items: [],
            stocks: [
              {
                id: "11111111-1111-1111-1111-111111111111",
                supplier_id: SUP_ID,
                item_id: ITEM_ID,
                sku: "WATER-10L",
                quantity_available: 50,
                quantity_reserved: 25,
                safety_buffer: 5,
                is_demonstration: true,
                updated_at: "2026-12-08T06:00:00Z",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/vehicles") || url.endsWith("/api/v1/roads")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith("/api/v1/deliveries")) {
        return new Response(
          JSON.stringify([
            {
              id: DEL_ID,
              request_id: REQ_ID,
              emergency_id: EM_ID,
              supplier_id: SUP_ID,
              vehicle_id: VEH_ID,
              items: [],
              route_segment_ids: [],
              total_distance_km: "34.700",
              estimated_minutes: "38.9",
              status: "scheduled",
              progress_pct: "0.0",
              safety_disclaimer: "Demo disclaimer",
              is_demonstration: true,
              provenance: "simulated_demo_data",
              created_at: "2026-12-08T06:00:00Z",
              updated_at: "2026-12-08T06:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/deliveries/${DEL_ID}/tracking`) && method === "PATCH") {
        return new Response(
          JSON.stringify({
            id: DEL_ID,
            request_id: REQ_ID,
            emergency_id: EM_ID,
            supplier_id: SUP_ID,
            vehicle_id: VEH_ID,
            items: [],
            route_segment_ids: [],
            total_distance_km: "34.700",
            estimated_minutes: "38.9",
            status: "en_route",
            progress_pct: "55.0",
            safety_disclaimer: "Demo disclaimer",
            is_demonstration: true,
            provenance: "simulated_demo_data",
            created_at: "2026-12-08T06:00:00Z",
            updated_at: "2026-12-08T06:05:00Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/agent-activities")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith("/api/v1/coordination/agents")) {
        return new Response(
          JSON.stringify([
            {
              agent_id: "agent-1-disaster-monitoring",
              agent_name: "Disaster Monitoring Agent",
              agent_role: "disaster_monitoring",
              description: "Monitors weather",
              input_contract: "MonitoringInput",
              output_contract: "DisasterAssessment",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/coordination/runs") && method === "POST") {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            idempotency_key: "gate-key",
            request_id: REQ_ID,
            emergency_id: EM_ID,
            workflow_state: "completed",
            state_history: ["created", "completed"],
            success: true,
            reused_from_idempotency: false,
            monitoring: null,
            supply: null,
            routing: null,
            fleet: null,
            coordination_plan: null,
            delivery_order: null,
            tracking_summary: null,
            compensation_performed: false,
            compensation_succeeded: null,
            failure_reason: null,
            traces: [],
            created_at: "2026-12-08T06:00:00Z",
            completed_at: "2026-12-08T06:00:01Z",
          }),
          { status: 201 }
        );
      }
      if (url.endsWith(`/api/v1/coordination/runs/${RUN_ID}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            idempotency_key: "gate-key",
            request_id: REQ_ID,
            emergency_id: EM_ID,
            workflow_state: "completed",
            state_history: ["created", "completed"],
            success: true,
            reused_from_idempotency: false,
            monitoring: {
              emergency_id: EM_ID,
              emergency_title: "Demo",
              severity: 4,
              weather_snapshot: {
                latitude: 14.25,
                longitude: 76.22,
                region_name: "Riverbend",
                observation: {
                  temperature_c: "25.0",
                  precipitation_mm: "8.0",
                  rain_mm: "8.0",
                  wind_speed_kmh: "20.0",
                  weather_code: 61,
                  observed_at: "2026-12-08T06:00:00Z",
                  provenance: "actual_weather_observation",
                },
                is_fallback: false,
                cache_hit: true,
                source_label: "CACHED: Open-Meteo API",
                fetched_at: "2026-12-08T06:01:00Z",
              },
              weather_risk: {
                region_name: "Riverbend",
                risk_level: "moderate",
                risk_score: "0.35",
                contributing_factors: [],
                forecast_peak_rain_mm: "8.0",
                provenance: "weather_derived_risk",
                is_verified_flood_detection: false,
                is_verified_road_closure: false,
                advisory_note: "Weather-derived estimate only.",
              },
              data_provenance: ["weather_derived_risk"],
              known_road_hazards: [],
              blocked_segment_codes: [],
              warnings: [],
              operational_precautions: [],
              summary: "Cached weather evaluated",
            },
            supply: null,
            routing: null,
            fleet: null,
            coordination_plan: null,
            delivery_order: {
              id: DEL_ID,
              request_id: REQ_ID,
              emergency_id: EM_ID,
              supplier_id: SUP_ID,
              vehicle_id: VEH_ID,
              items: [],
              route_segment_ids: [],
              total_distance_km: "34.700",
              estimated_minutes: "38.9",
              status: "scheduled",
              progress_pct: "0.0",
              safety_disclaimer: "Demo",
              is_demonstration: true,
              provenance: "simulated_demo_data",
              created_at: "2026-12-08T06:00:00Z",
              updated_at: "2026-12-08T06:00:00Z",
            },
            tracking_summary: null,
            compensation_performed: false,
            compensation_succeeded: null,
            failure_reason: null,
            traces: [],
            created_at: "2026-12-08T06:00:00Z",
            completed_at: "2026-12-08T06:00:01Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/coordination/runs/${RUN_ID}/activities`)) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    // Verify dynamic Total Inventory = 75 (50 available · 25 reserved)
    expect(await screen.findByText("75")).toBeInTheDocument();
    expect(screen.getByText("50 available · 25 reserved")).toBeInTheDocument();

    // Run coordination -> verify cached weather badge & run vs delivery completion distinction
    fireEvent.click(screen.getByRole("button", { name: /Coordinate Relief Swarm/i }));
    const btns = screen.getAllByRole("button", { name: /Coordinate Relief Swarm/i });
    fireEvent.click(btns[btns.length - 1]);
    await screen.findByText(/Coordination Completed & Delivery Scheduled/i);

    fireEvent.click(screen.getByRole("button", { name: /Open AI Agent Activity/i }));
    expect(await screen.findByText("CACHED WEATHER")).toBeInTheDocument();
    expect(screen.getByText("CACHED: Open-Meteo API")).toBeInTheDocument();
    expect(screen.getByText(/physical delivery requires verified field completion/i)).toBeInTheDocument();

    // Return to Command Centre -> verify CACHED WEATHER indicator on dashboard too
    fireEvent.click(screen.getByRole("button", { name: /Command Centre/i }));
    expect(await screen.findByText("CACHED WEATHER")).toBeInTheDocument();

    // Verify Delivery Tracking displays feedback after transition
    fireEvent.click(screen.getByRole("button", { name: /Delivery Tracking/i }));
    fireEvent.click(await screen.findByRole("button", { name: /Mark In Transit/i }));
    expect(await screen.findByText(/updated to 'EN_ROUTE' \(55.0%\)/i)).toBeInTheDocument();
  });
});

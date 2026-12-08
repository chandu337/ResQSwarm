import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";

// Provide an authenticated Firebase operator session so operational UI views render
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

// Lightweight Leaflet mock for jsdom unit tests (no canvas/SVG layout engine in jsdom)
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

const MOCK_EMERGENCY_ID = "249c3638-600d-568b-aae2-d5ef905373b8";
const MOCK_REQUEST_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
const MOCK_SUPPLIER_ID = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";
const MOCK_ITEM_ID = "cccccccc-cccc-cccc-cccc-cccccccccccc";
const MOCK_VEHICLE_ID = "dddddddd-dddd-dddd-dddd-dddddddddddd";
const MOCK_RUN_ID = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee";
const MOCK_DELIVERY_ID = "ffffffff-ffff-ffff-ffff-ffffffffffff";

function createFetchMock() {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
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
            id: MOCK_EMERGENCY_ID,
            title: "DEMONSTRATION DATA: Riverbend Valley Monsoon Flood",
            disaster_type: "flood",
            severity: 4,
            status: "active",
            epicenter: { latitude: 14.25, longitude: 76.22, name: "Riverbend" },
            affected_radius_km: "18.5",
            affected_locations: [
              {
                latitude: 14.29,
                longitude: 76.27,
                name: "Alderbrook Village",
                region: "Riverbend Valley",
              },
            ],
            description: "DEMONSTRATION DATA flood scenario.",
            is_demonstration: true,
            provenance: "simulated_demo_data",
            reported_at: "2026-12-08T06:00:00Z",
            updated_at: "2026-12-08T06:00:00Z",
          },
        ]),
        { status: 200 }
      );
    }
    if (url.endsWith("/api/v1/relief-requests") && method === "GET") {
      return new Response(
        JSON.stringify([
          {
            id: MOCK_REQUEST_ID,
            emergency_id: MOCK_EMERGENCY_ID,
            requester_name: "Alderbrook Shelter (Demo)",
            destination_name: "Alderbrook Village",
            destination: { latitude: 14.29, longitude: 76.27 },
            destination_node_id: "V-ALDER",
            urgency: "critical",
            items: [{ item_id: MOCK_ITEM_ID, sku: "WATER-10L", quantity: 40 }],
            notes: "Bridge submerged.",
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
      return new Response(
        JSON.stringify([
          {
            id: MOCK_SUPPLIER_ID,
            name: "DEMONSTRATION DATA: Northridge Relief Depot",
            region: "Northridge Highlands",
            location: { latitude: 14.42, longitude: 76.22 },
            node_id: "S-NORTH",
            status: "operational",
            contact_code: "DEPOT-NORTH-01",
            is_demonstration: true,
            provenance: "simulated_demo_data",
            updated_at: "2026-12-08T06:00:00Z",
          },
        ]),
        { status: 200 }
      );
    }
    if (url.endsWith("/api/v1/inventory")) {
      return new Response(
        JSON.stringify({
          items: [
            {
              id: MOCK_ITEM_ID,
              sku: "WATER-10L",
              name: "Drinking Water Pack (10L)",
              category: "water",
              unit: "pack",
              unit_weight_kg: "10.50",
              unit_volume_m3: "0.012",
              description: "Potable drinking water",
            },
          ],
          stocks: [
            {
              id: "11111111-1111-1111-1111-111111111111",
              supplier_id: MOCK_SUPPLIER_ID,
              item_id: MOCK_ITEM_ID,
              sku: "WATER-10L",
              quantity_available: 120,
              quantity_reserved: 0,
              safety_buffer: 10,
              is_demonstration: true,
              updated_at: "2026-12-08T06:00:00Z",
            },
          ],
        }),
        { status: 200 }
      );
    }
    if (url.endsWith("/api/v1/vehicles")) {
      return new Response(
        JSON.stringify([
          {
            id: MOCK_VEHICLE_ID,
            callsign: "RESQ-4X4-01",
            vehicle_type: "4x4_truck",
            status: "available",
            current_location: { latitude: 14.42, longitude: 76.22 },
            current_node_id: "S-NORTH",
            home_region: "Northridge Highlands",
            max_weight_kg: "2500.00",
            max_volume_m3: "12.000",
            flood_capable: true,
            assigned_delivery_id: null,
            is_demonstration: true,
            provenance: "simulated_demo_data",
            updated_at: "2026-12-08T06:00:00Z",
          },
        ]),
        { status: 200 }
      );
    }
    if (url.endsWith("/api/v1/roads")) {
      return new Response(
        JSON.stringify([
          {
            id: "22222222-2222-2222-2222-222222222222",
            code: "RS-05",
            name: "Alderbrook Ridge Bypass",
            from_node_id: "J-RIDGE",
            to_node_id: "V-ALDER",
            from_location: { latitude: 14.36, longitude: 76.26, name: "North Ridge Junction" },
            to_location: { latitude: 14.29, longitude: 76.27, name: "Alderbrook Village" },
            distance_km: "9.1",
            base_speed_kmh: "50",
            flood_prone: false,
            status: "open",
            closure_verified: false,
            hazard_reason: null,
            bidirectional: true,
            is_demonstration: true,
            provenance: "simulated_demo_data",
            updated_at: "2026-12-08T06:00:00Z",
          },
        ]),
        { status: 200 }
      );
    }
    if (url.endsWith("/api/v1/deliveries")) {
      return new Response(
        JSON.stringify([
          {
            id: MOCK_DELIVERY_ID,
            request_id: MOCK_REQUEST_ID,
            emergency_id: MOCK_EMERGENCY_ID,
            supplier_id: MOCK_SUPPLIER_ID,
            vehicle_id: MOCK_VEHICLE_ID,
            items: [
              {
                item_id: MOCK_ITEM_ID,
                sku: "WATER-10L",
                name: "Drinking Water Pack (10L)",
                quantity: 40,
                total_weight_kg: "420.00",
                total_volume_m3: "0.480",
              },
            ],
            route_segment_ids: [],
            total_distance_km: "17.300",
            estimated_minutes: "19.1",
            status: "scheduled",
            progress_pct: "0.0",
            safety_disclaimer: "DEMONSTRATION DATA disclaimer.",
            is_demonstration: true,
            provenance: "simulated_demo_data",
            created_at: "2026-12-08T06:00:00Z",
            updated_at: "2026-12-08T06:00:00Z",
          },
        ]),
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
            description: "Monitors weather and road hazards",
            input_contract: "MonitoringInput",
            output_contract: "DisasterAssessment",
          },
          {
            agent_id: "agent-2-supply-inventory",
            agent_name: "Supply and Inventory Agent",
            agent_role: "supply_inventory",
            description: "Plans inventory allocation",
            input_contract: "SupplyInput",
            output_contract: "SupplyAssessment",
          },
        ]),
        { status: 200 }
      );
    }
    if (url.endsWith("/api/v1/coordination/runs") && method === "POST") {
      return new Response(
        JSON.stringify({
          run_id: MOCK_RUN_ID,
          idempotency_key: "coord-test-key",
          request_id: MOCK_REQUEST_ID,
          emergency_id: MOCK_EMERGENCY_ID,
          workflow_state: "completed",
          state_history: ["created", "monitoring", "planning", "validating", "reserving", "dispatching", "completed"],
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
    if (url.endsWith(`/api/v1/coordination/runs/${MOCK_RUN_ID}`)) {
      return new Response(
        JSON.stringify({
          run_id: MOCK_RUN_ID,
          idempotency_key: "coord-test-key",
          request_id: MOCK_REQUEST_ID,
          emergency_id: MOCK_EMERGENCY_ID,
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
          tracking_summary: {
            run_id: MOCK_RUN_ID,
            delivery_id: MOCK_DELIVERY_ID,
            tracking_stage: "order_created",
            workflow_state: "completed",
            incomplete_or_failed: false,
            operational_summary: "Tracking stage recorded.",
          },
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
    if (url.endsWith(`/api/v1/coordination/runs/${MOCK_RUN_ID}/activities`)) {
      return new Response(
        JSON.stringify([
          {
            id: "99999999-9999-9999-9999-999999999999",
            run_id: MOCK_RUN_ID,
            emergency_id: MOCK_EMERGENCY_ID,
            request_id: MOCK_REQUEST_ID,
            agent_id: "agent-1-disaster-monitoring",
            agent_name: "Disaster Monitoring Agent",
            agent_role: "disaster_monitoring",
            sequence: 1,
            action: "assess_disaster_and_weather",
            input_summary: "Emergency",
            output_summary: "Risk assessed",
            decision_summary: "Weather-derived risk moderate; 2 blocked roads noted.",
            status: "warning",
            error_message: null,
            used_external_ai: false,
            started_at: "2026-12-08T06:00:00Z",
            completed_at: "2026-12-08T06:00:01Z",
            duration_ms: 12,
            provenance_tags: ["weather_derived_risk"],
            details: {},
            is_demonstration: true,
            created_at: "2026-12-08T06:00:01Z",
          },
        ]),
        { status: 200 }
      );
    }

    return new Response(JSON.stringify({ detail: `Unhandled mock URL: ${url}` }), {
      status: 404,
    });
  });
}

describe("ResQSwarm Command Centre UI", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders dashboard data, triggers swarm coordination, and enforces verified delivery completion", async () => {
    const fetchMock = createFetchMock();
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    // 1. Command Centre loads backend summary & branding
    expect(await screen.findByText("RESQSWARM")).toBeInTheDocument();
    expect(await screen.findByText("Backend Operational")).toBeInTheDocument();
    expect((await screen.findAllByText("Alderbrook Village")).length).toBeGreaterThanOrEqual(1);

    // 2. Coordinate Relief Swarm confirmation modal -> POST + trace retrieval
    fireEvent.click(screen.getByRole("button", { name: /Coordinate Relief Swarm/i }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    const confirmButtons = screen.getAllByRole("button", {
      name: /Coordinate Relief Swarm/i,
    });
    fireEvent.click(confirmButtons[confirmButtons.length - 1]);

    await waitFor(() => {
      expect(
        screen.getByText(/Coordination Completed & Delivery Scheduled/i)
      ).toBeInTheDocument();
    });

    // Navigate to AI Agent Activity from modal
    fireEvent.click(screen.getByRole("button", { name: /Open AI Agent Activity/i }));
    expect(
      await screen.findByText(/Weather-derived risk moderate; 2 blocked roads noted\./i)
    ).toBeInTheDocument();

    // 3. Navigate to Delivery Tracking and check verified completion guard
    fireEvent.click(screen.getByRole("button", { name: /Delivery Tracking/i }));
    const confirmCompleteBtn = await screen.findByRole("button", {
      name: /Confirm Completed/i,
    });
    expect(confirmCompleteBtn).toBeDisabled();

    fireEvent.click(screen.getByLabelText(/Verified physical completion/i));
    expect(confirmCompleteBtn).toBeEnabled();

    // 4. Navigate to Relief Requests and verify client validation on 0 quantity
    fireEvent.click(screen.getByRole("button", { name: /Relief Requests/i }));
    fireEvent.click(screen.getByRole("button", { name: /Create Relief Request/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Enter a positive quantity for at least one supply item/i
    );

    // 5. Navigate to Inventory, Disaster Map, and Fleet Management
    fireEvent.click(screen.getByRole("button", { name: /Inventory & Suppliers/i }));
    expect(await screen.findByText(/Regional Stock Balances/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Disaster Map/i }));
    expect(await screen.findByTestId("mock-leaflet-map")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Fleet Management/i }));
    expect(
      await screen.findByText(/SIMULATED VEHICLE LOCATION \(NOT LIVE GPS\)/i)
    ).toBeInTheDocument();
  });
});

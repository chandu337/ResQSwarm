import { fireEvent, render, screen } from "@testing-library/react";
import axe from "axe-core";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

const mockAuthState = vi.hoisted(() => ({
  currentUser: null as null | {
    uid: string;
    email: string;
    displayName: string | null;
    emailVerified: boolean;
    getIdToken: (forceRefresh?: boolean) => Promise<string>;
  },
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

vi.mock("../lib/firebase", () => ({
  getFirebaseAuthInstance: () => ({
    get currentUser() {
      return mockAuthState.currentUser;
    },
  }),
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
    onNext(mockAuthState.currentUser);
    return () => {};
  },
  signInWithEmailAndPassword: vi.fn(),
  signOut: vi.fn().mockResolvedValue(undefined),
}));

const EM_ID = "249c3638-600d-568b-aae2-d5ef905373b8";
const REQ_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
const SUP_ID = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";
const ITEM_ID = "cccccccc-cccc-cccc-cccc-cccccccccccc";
const VEH_ID = "dddddddd-dddd-dddd-dddd-dddddddddddd";
const RUN_ID = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee";
const DEL_ID = "ffffffff-ffff-ffff-ffff-ffffffffffff";

function createPublicDemoSnapshotResponse() {
  return {
    scenario_name: "Riverbend Valley Monsoon Flood (Seeded Public Demo)",
    read_only: true,
    health: {
      status: "operational",
      service: "ResQSwarm API",
      version: "0.1.0",
      app_mode: "production",
    },
    emergencies: [
      {
        id: EM_ID,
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
    ],
    relief_requests: [
      {
        id: REQ_ID,
        emergency_id: EM_ID,
        requester_name: "Alderbrook Shelter (Demo)",
        destination_name: "Alderbrook Village",
        destination: { latitude: 14.29, longitude: 76.27 },
        destination_node_id: "V-ALDER",
        urgency: "critical",
        items: [{ item_id: ITEM_ID, sku: "WATER-10L", quantity: 40 }],
        notes: "Bridge submerged.",
        status: "pending",
        is_demonstration: true,
        provenance: "simulated_demo_data",
        created_at: "2026-12-08T06:00:00Z",
        updated_at: "2026-12-08T06:00:00Z",
      },
    ],
    suppliers: [
      {
        id: SUP_ID,
        name: "DEMONSTRATION DATA: Northridge Relief Depot",
        region: "Northridge Highlands",
        location: { latitude: 14.42, longitude: 76.22 },
        node_id: "SUP-NORTH",
        status: "operational",
        contact_code: "NR-DEPOT-01",
        is_demonstration: true,
        provenance: "simulated_demo_data",
        updated_at: "2026-12-08T06:00:00Z",
      },
    ],
    inventory: {
      items: [
        {
          id: ITEM_ID,
          sku: "WATER-10L",
          name: "Potable Water Jerrycan (10L)",
          category: "water",
          unit: "jerrycan",
          unit_weight_kg: "10.5",
          unit_volume_m3: "0.012",
          description: "Potable water.",
        },
      ],
      stocks: [
        {
          id: "99999999-9999-9999-9999-999999999999",
          supplier_id: SUP_ID,
          item_id: ITEM_ID,
          sku: "WATER-10L",
          quantity_available: 120,
          quantity_reserved: 20,
          safety_buffer: 10,
          is_demonstration: true,
          updated_at: "2026-12-08T06:00:00Z",
        },
      ],
    },
    vehicles: [
      {
        id: VEH_ID,
        callsign: "RESQ-4X4-01",
        vehicle_type: "4x4_truck",
        status: "available",
        current_location: { latitude: 14.42, longitude: 76.22, name: "Northridge" },
        current_node_id: "SUP-NORTH",
        home_region: "Northridge Highlands",
        max_weight_kg: "1500.0",
        max_volume_m3: "6.5",
        flood_capable: true,
        assigned_delivery_id: null,
        is_demonstration: true,
        provenance: "simulated_demo_data",
        updated_at: "2026-12-08T06:00:00Z",
      },
    ],
    roads: [
      {
        id: "88888888-8888-8888-8888-888888888888",
        code: "RS-01",
        name: "Northridge Ridgeway",
        from_node_id: "SUP-NORTH",
        to_node_id: "V-ALDER",
        from_location: { latitude: 14.42, longitude: 76.22 },
        to_location: { latitude: 14.29, longitude: 76.27 },
        distance_km: "12.5",
        base_speed_kmh: "40.0",
        flood_prone: false,
        status: "open",
        closure_verified: false,
        hazard_reason: null,
        bidirectional: true,
        is_demonstration: true,
        provenance: "simulated_demo_data",
        updated_at: "2026-12-08T06:00:00Z",
      },
    ],
    deliveries: [
      {
        id: DEL_ID,
        request_id: REQ_ID,
        emergency_id: EM_ID,
        supplier_id: SUP_ID,
        vehicle_id: VEH_ID,
        items: [
          {
            item_id: ITEM_ID,
            sku: "WATER-10L",
            name: "Potable Water Jerrycan (10L)",
            quantity: 20,
            total_weight_kg: "210.0",
            total_volume_m3: "0.24",
          },
        ],
        route_segment_ids: ["88888888-8888-8888-8888-888888888888"],
        total_distance_km: "12.5",
        estimated_minutes: "18.8",
        status: "scheduled",
        progress_pct: "15.0",
        safety_disclaimer: "DEMONSTRATION DATA route.",
        is_demonstration: true,
        provenance: "simulated_demo_data",
        created_at: "2026-12-08T06:00:00Z",
        updated_at: "2026-12-08T06:00:00Z",
      },
    ],
    agent_activities: [
      {
        id: "77777777-7777-7777-7777-777777777777",
        run_id: RUN_ID,
        emergency_id: EM_ID,
        request_id: REQ_ID,
        agent_id: "monitoring-01",
        agent_name: "Disaster Monitoring Agent",
        agent_role: "disaster_monitoring",
        sequence: 1,
        action: "assess_hazards",
        input_summary: "Seeded flood zone",
        output_summary: "Flood severity 4 active",
        decision_summary: "Flagged submerged crossings.",
        status: "completed",
        error_message: null,
        used_external_ai: false,
        started_at: "2026-12-08T06:00:00Z",
        completed_at: "2026-12-08T06:00:01Z",
        duration_ms: 12,
        provenance_tags: ["simulated_demo_data"],
        details: {},
        is_demonstration: true,
        created_at: "2026-12-08T06:00:01Z",
      },
    ],
    agent_descriptors: [
      {
        agent_id: "monitoring-01",
        agent_name: "Disaster Monitoring Agent",
        agent_role: "disaster_monitoring",
        description: "Assesses active disaster alerts and weather hazards.",
        input_contract: "MonitoringInput",
        output_contract: "DisasterAssessment",
      },
    ],
  };
}

describe("ResQSwarm Public Read-Only Demo Experience", () => {
  beforeEach(() => {
    mockAuthState.currentUser = null;
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("allows entering public demo without login, shows persistent banner, hides mutations, and exits cleanly", async () => {
    const fetchCalls: Array<{ url: string; method: string; auth: string | null }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      const headers = new Headers(init?.headers);
      fetchCalls.push({ url, method, auth: headers.get("Authorization") });

      if (url.endsWith("/api/v1/public-demo/snapshot")) {
        return new Response(JSON.stringify(createPublicDemoSnapshotResponse()), {
          status: 200,
        });
      }
      return new Response(JSON.stringify({ detail: "Unauthorized" }), { status: 401 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const { container } = render(<App />);

    // Enter public demo directly from LoginPage
    fireEvent.click(
      screen.getByRole("button", { name: /Explore Public Demo \(Read Only\)/i })
    );

    // Persistent read-only indicator & guest badge appear
    expect(await screen.findByTestId("public-demo-banner")).toHaveTextContent(
      "PUBLIC DEMO — READ ONLY"
    );
    expect(screen.getByTestId("public-demo-guest-badge")).toHaveTextContent(
      "Public Demo Guest"
    );
    expect(
      (await screen.findAllByText("Alderbrook Village")).length
    ).toBeGreaterThan(0);

    // Only public demo snapshot was requested with NO fake Bearer token
    expect(fetchCalls).toHaveLength(1);
    expect(fetchCalls[0].url).toContain("/api/v1/public-demo/snapshot");
    expect(fetchCalls[0].auth).toBeNull();

    // Command Centre hides Coordinate Relief Swarm mutation button
    expect(
      screen.queryByRole("button", { name: /Coordinate Relief Swarm/i })
    ).not.toBeInTheDocument();
    expect(screen.getByText("Read-Only Demo")).toBeInTheDocument();

    // Relief Requests view hides create form and coordination action
    fireEvent.click(screen.getByRole("button", { name: /Relief Requests/i }));
    expect(screen.getByText(/Public Demo Mode — Submissions Disabled/i)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Create Relief Request/i })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Coordinate Relief Swarm/i })
    ).not.toBeInTheDocument();

    // Delivery Tracking hides dispatch mutation buttons on scheduled deliveries
    fireEvent.click(screen.getByRole("button", { name: /Delivery Tracking/i }));
    expect(screen.getByText(/Read-only public demo — dispatch lifecycle actions require Firebase operator sign-in/i)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Mark Dispatched/i })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Confirm Completed/i })
    ).not.toBeInTheDocument();

    // Other read-only tabs work cleanly
    fireEvent.click(screen.getByRole("button", { name: /Disaster Map/i }));
    expect(screen.getByTestId("mock-leaflet-map")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /AI Agent Activity/i }));
    expect(screen.getAllByText(/Disaster Monitoring Agent/i).length).toBeGreaterThan(0);

    const axeResults = await axe.run(container, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(axeResults.violations).toEqual([]);

    // Operator Sign In exits read-only demo back to LoginPage
    fireEvent.click(screen.getByRole("button", { name: /Operator Sign In/i }));
    expect(await screen.findByText("RESQSWARM COMMAND CENTRE")).toBeInTheDocument();
    expect(screen.queryByTestId("public-demo-banner")).not.toBeInTheDocument();
  });
});

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import axe from "axe-core";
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

async function expectZeroAxeViolations(container: HTMLElement) {
  const results = await axe.run(container, {
    rules: {
      // jsdom does not compute visual canvas contrast pixels
      "color-contrast": { enabled: false },
    },
  });
  expect(results.violations).toEqual([]);
}

describe("ResQSwarm Failure Recovery, Idempotency, Empty States & Accessibility", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("handles initial API outage and recovers via Retry button", async () => {
    let shouldFail = true;
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (shouldFail) {
        return new Response(JSON.stringify({ detail: "Backend unavailable" }), {
          status: 503,
        });
      }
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
      if (url.endsWith("/api/v1/inventory")) {
        return new Response(JSON.stringify({ items: [], stocks: [] }), { status: 200 });
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const { container } = render(<App />);

    // Loading state renders initially
    expect(screen.getByText(/Connecting to ResQSwarm API/i)).toBeInTheDocument();

    // Error state displays on failure
    expect(await screen.findByRole("alert")).toHaveTextContent(/Backend unavailable/i);
    expect(screen.getByText("Backend Unreachable")).toBeInTheDocument();

    // Retry recovers cleanly into Empty states
    shouldFail = false;
    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));

    expect(await screen.findByText("Backend Operational")).toBeInTheDocument();
    expect(await screen.findByText("No Pending Requests")).toBeInTheDocument();
    expect(screen.getByText("No Delivery Orders")).toBeInTheDocument();
    await expectZeroAxeViolations(container);
  });

  it("submits relief requests, reuses idempotency key on coordination retry, and passes axe checks", async () => {
    const requestsStore = [
      {
        id: REQ_ID,
        emergency_id: EM_ID,
        requester_name: "Alderbrook Shelter",
        destination_name: "Alderbrook Village",
        destination: { latitude: 14.29, longitude: 76.27 },
        destination_node_id: "V-ALDER",
        urgency: "critical",
        items: [{ item_id: ITEM_ID, sku: "WATER-10L", quantity: 40 }],
        notes: "Submerged bridge",
        status: "pending",
        is_demonstration: true,
        provenance: "simulated_demo_data",
        created_at: "2026-12-08T06:00:00Z",
        updated_at: "2026-12-08T06:00:00Z",
      },
    ];
    const observedIdempotencyKeys: string[] = [];
    let coordAttempts = 0;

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
              title: "DEMONSTRATION DATA: Riverbend Flood",
              disaster_type: "flood",
              severity: 4,
              status: "active",
              epicenter: { latitude: 14.25, longitude: 76.22, name: "Riverbend" },
              affected_radius_km: "18.5",
              affected_locations: [
                { latitude: 14.29, longitude: 76.27, name: "Alderbrook Village" },
              ],
              description: "Demo flood",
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
        return new Response(JSON.stringify(requestsStore), { status: 200 });
      }
      if (url.endsWith("/api/v1/relief-requests") && method === "POST") {
        const created = {
          id: "11111111-2222-3333-4444-555555555555",
          emergency_id: EM_ID,
          requester_name: "Field Relief Coordinator",
          destination_name: "Alderbrook Village",
          destination: { latitude: 14.29, longitude: 76.27 },
          destination_node_id: "V-ALDER",
          urgency: "high",
          items: [{ item_id: ITEM_ID, sku: "WATER-10L", quantity: 15 }],
          notes: "Extra water",
          status: "pending",
          is_demonstration: true,
          provenance: "simulated_demo_data",
          created_at: "2026-12-08T06:05:00Z",
          updated_at: "2026-12-08T06:05:00Z",
        };
        requestsStore.push(created);
        return new Response(JSON.stringify(created), { status: 201 });
      }
      if (url.endsWith("/api/v1/suppliers")) {
        return new Response(
          JSON.stringify([
            {
              id: SUP_ID,
              name: "DEMONSTRATION DATA: Northridge Depot",
              region: "Northridge",
              location: { latitude: 14.42, longitude: 76.22 },
              node_id: "S-NORTH",
              status: "operational",
              contact_code: "DEPOT-01",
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
                id: ITEM_ID,
                sku: "WATER-10L",
                name: "Drinking Water Pack (10L)",
                category: "water",
                unit: "pack",
                unit_weight_kg: "10.50",
                unit_volume_m3: "0.012",
                description: "Water",
              },
            ],
            stocks: [],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/vehicles")) {
        return new Response(
          JSON.stringify([
            {
              id: VEH_ID,
              callsign: "RESQ-4X4-01",
              vehicle_type: "4x4_truck",
              status: "available",
              current_location: { latitude: 14.42, longitude: 76.22 },
              current_node_id: "S-NORTH",
              home_region: "Northridge",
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
              id: "33333333-3333-3333-3333-333333333333",
              code: "RS-04",
              name: "Alderbrook Low Bridge",
              from_node_id: "J-VALLEY",
              to_node_id: "V-ALDER",
              from_location: { latitude: 14.25, longitude: 76.22, name: "Valley Jct" },
              to_location: { latitude: 14.29, longitude: 76.27, name: "Alderbrook Village" },
              distance_km: "6.8",
              base_speed_kmh: "40",
              flood_prone: true,
              status: "blocked",
              closure_verified: true,
              hazard_reason: "Submerged bridge",
              bidirectional: true,
              is_demonstration: true,
              provenance: "verified_road_closure",
              updated_at: "2026-12-08T06:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/deliveries")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith("/api/v1/agent-activities")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith("/api/v1/coordination/agents")) {
        const roles = [
          ["agent-1-disaster-monitoring", "Disaster Monitoring Agent", "disaster_monitoring"],
          ["agent-2-supply-inventory", "Supply and Inventory Agent", "supply_inventory"],
          ["agent-3-route-optimisation", "Route Optimisation Agent", "route_optimisation"],
          ["agent-4-fleet-management", "Fleet Management Agent", "fleet_management"],
          ["agent-5-relief-coordination", "Relief Coordination Agent", "relief_coordination"],
          ["agent-6-tracking-reporting", "Tracking and Reporting Agent", "tracking_reporting"],
        ];
        return new Response(
          JSON.stringify(
            roles.map(([id, name, role]) => ({
              agent_id: id,
              agent_name: name,
              agent_role: role,
              description: `${name} description`,
              input_contract: "Input",
              output_contract: "Output",
            }))
          ),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/coordination/runs") && method === "POST") {
        const headers = new Headers(init?.headers);
        observedIdempotencyKeys.push(headers.get("Idempotency-Key") ?? "");
        coordAttempts += 1;
        if (coordAttempts === 1) {
          return new Response(
            JSON.stringify({ detail: "Temporary coordination timeout" }),
            { status: 503 }
          );
        }
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            idempotency_key: observedIdempotencyKeys[0],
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
            idempotency_key: observedIdempotencyKeys[0],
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
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/coordination/runs/${RUN_ID}/activities`)) {
        const roles = [
          ["agent-1-disaster-monitoring", "Disaster Monitoring Agent", "disaster_monitoring"],
          ["agent-2-supply-inventory", "Supply and Inventory Agent", "supply_inventory"],
          ["agent-3-route-optimisation", "Route Optimisation Agent", "route_optimisation"],
          ["agent-4-fleet-management", "Fleet Management Agent", "fleet_management"],
          ["agent-5-relief-coordination", "Relief Coordination Agent", "relief_coordination"],
          ["agent-6-tracking-reporting", "Tracking and Reporting Agent", "tracking_reporting"],
        ];
        return new Response(
          JSON.stringify(
            roles.map(([id, name, role], idx) => ({
              id: `00000000-0000-0000-0000-00000000000${idx + 1}`,
              run_id: RUN_ID,
              emergency_id: EM_ID,
              request_id: REQ_ID,
              agent_id: id,
              agent_name: name,
              agent_role: role,
              sequence: idx + 1,
              action: "step",
              input_summary: "in",
              output_summary: "out",
              decision_summary: `${name} trace decision`,
              status: "completed",
              error_message: null,
              used_external_ai: false,
              started_at: "2026-12-08T06:00:00Z",
              completed_at: "2026-12-08T06:00:01Z",
              duration_ms: 5,
              provenance_tags: ["simulated_demo_data"],
              details: {},
              is_demonstration: true,
              created_at: "2026-12-08T06:00:01Z",
            }))
          ),
          { status: 200 }
        );
      }

      return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const { container } = render(<App />);
    await screen.findByText("Backend Operational");

    // Mobile drawer toggle opens and closes navigation cleanly
    const mobileBtn = screen.getByRole("button", { name: /Open navigation menu/i });
    expect(mobileBtn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(mobileBtn);
    expect(
      screen.getByRole("button", { name: /Close navigation menu/i })
    ).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(screen.getByRole("button", { name: /Close navigation menu/i }));

    // Open Coordination Modal -> first attempt fails -> second attempt reuses exact same Idempotency-Key
    fireEvent.click(screen.getByRole("button", { name: /Coordinate Relief Swarm/i }));
    const confirmBtns = screen.getAllByRole("button", {
      name: /Coordinate Relief Swarm/i,
    });
    fireEvent.click(confirmBtns[confirmBtns.length - 1]);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Temporary coordination timeout/i
    );

    const retryConfirmBtns = screen.getAllByRole("button", {
      name: /Coordinate Relief Swarm/i,
    });
    fireEvent.click(retryConfirmBtns[retryConfirmBtns.length - 1]);

    await waitFor(() => {
      expect(
        screen.getByText(/Coordination Completed & Delivery Scheduled/i)
      ).toBeInTheDocument();
    });
    expect(observedIdempotencyKeys).toHaveLength(2);
    expect(observedIdempotencyKeys[0]).toBe(observedIdempotencyKeys[1]);

    // Inspect all 6 persisted agent traces + run axe accessibility check
    fireEvent.click(screen.getByRole("button", { name: /Open AI Agent Activity/i }));
    expect(await screen.findByText(/Tracking and Reporting Agent trace decision/i)).toBeInTheDocument();
    await expectZeroAxeViolations(container);

    // Check Disaster Map provenance labels
    fireEvent.click(screen.getByRole("button", { name: /Disaster Map/i }));
    expect((await screen.findAllByText("VERIFIED ROAD CLOSURE")).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("WEATHER-DERIVED RISK")).toBeInTheDocument();
    expect(screen.getByText("SIMULATED VEHICLE LOCATION")).toBeInTheDocument();

    // Submit a new relief request cleanly
    fireEvent.click(screen.getByRole("button", { name: /Relief Requests/i }));
    fireEvent.change(screen.getByLabelText(/Drinking Water Pack/i), {
      target: { value: "15" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Create Relief Request/i }));
    expect(
      await screen.findByText(/Relief request created for Alderbrook Village/i)
    ).toBeInTheDocument();
    await expectZeroAxeViolations(container);
  });
});

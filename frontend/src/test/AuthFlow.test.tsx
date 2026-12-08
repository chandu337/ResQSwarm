import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
  listeners: new Set<(user: unknown) => void>(),
  shouldConfigure: true,
}));

const signInMock = vi.hoisted(() => vi.fn());
const signOutMock = vi.hoisted(() => vi.fn());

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
  getFirebaseAuthInstance: () =>
    mockAuthState.shouldConfigure
      ? {
          get currentUser() {
            return mockAuthState.currentUser;
          },
        }
      : null,
  isFirebaseConfigured: () => mockAuthState.shouldConfigure,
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
    mockAuthState.listeners.add(onNext);
    onNext(mockAuthState.currentUser);
    return () => {
      mockAuthState.listeners.delete(onNext);
    };
  },
  signInWithEmailAndPassword: signInMock,
  signOut: signOutMock,
}));

function stubBasicOperationalApi(
  onCall?: (url: string, init?: RequestInit) => Response | Promise<Response>
) {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    if (onCall) {
      const custom = await onCall(url, init);
      return custom;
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
}

describe("ResQSwarm Firebase Auth Flow, Protected Routes & Bearer Token Handling", () => {
  beforeEach(() => {
    mockAuthState.currentUser = null;
    mockAuthState.listeners.clear();
    mockAuthState.shouldConfigure = true;
    signInMock.mockReset();
    signOutMock.mockReset();
    signOutMock.mockImplementation(async () => {
      mockAuthState.currentUser = null;
      for (const listener of mockAuthState.listeners) {
        listener(null);
      }
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("blocks unauthenticated access to all operational routes and passes axe on LoginPage", async () => {
    const fetchMock = stubBasicOperationalApi();
    vi.stubGlobal("fetch", fetchMock);

    const { container } = render(<App />);

    expect(screen.getByText("RESQSWARM COMMAND CENTRE")).toBeInTheDocument();
    expect(screen.getByLabelText("Operator Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();

    // Protected workspace navigation and operational fetches must not load when signed out
    expect(screen.queryByText("Operations Modules")).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();

    const axeResults = await axe.run(container, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(axeResults.violations).toEqual([]);
  });

  it("displays an error on invalid login credentials without granting access", async () => {
    vi.stubGlobal("fetch", stubBasicOperationalApi());
    signInMock.mockRejectedValueOnce({ code: "auth/invalid-credential" });

    render(<App />);

    fireEvent.change(screen.getByLabelText("Operator Email"), {
      target: { value: "wrong@resqswarm.org" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "wrong-password" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign In to Command Centre/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/Invalid email or password/i);
    expect(screen.queryByText("Operations Modules")).not.toBeInTheDocument();
  });

  it("signs in, shows authenticated email, sends Bearer tokens, and signs out cleanly", async () => {
    const seenAuthHeaders: Array<string | null> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const headers = new Headers(init?.headers);
      seenAuthHeaders.push(headers.get("Authorization"));
      const url = typeof input === "string" ? input : input.toString();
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

    const getIdTokenMock = vi.fn(async (forceRefresh?: boolean) =>
      forceRefresh ? "refreshed-firebase-jwt" : "initial-firebase-jwt"
    );

    signInMock.mockImplementationOnce(async (_auth, email: string) => {
      const signedInUser = {
        uid: "uid-dispatcher-01",
        email,
        displayName: "Dispatcher",
        emailVerified: true,
        getIdToken: getIdTokenMock,
      };
      mockAuthState.currentUser = signedInUser;
      return { user: signedInUser };
    });

    render(<App />);

    fireEvent.change(screen.getByLabelText("Operator Email"), {
      target: { value: "dispatcher@resqswarm.org" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "valid-password" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign In to Command Centre/i }));

    // Protected workspace loads and displays authenticated operator email
    expect(await screen.findByTestId("authenticated-operator-email")).toHaveTextContent(
      "dispatcher@resqswarm.org"
    );
    expect(await screen.findByText("Backend Operational")).toBeInTheDocument();

    // Every API call carries the Firebase Bearer token (and no X-Operator-Id)
    expect(seenAuthHeaders.length).toBeGreaterThan(0);
    expect(seenAuthHeaders.every((hdr) => hdr === "Bearer initial-firebase-jwt")).toBe(true);

    // Sign out returns user to login screen
    fireEvent.click(screen.getByRole("button", { name: /Sign out/i }));
    await waitFor(() => {
      expect(signOutMock).toHaveBeenCalledTimes(1);
    });
    expect(await screen.findByText("RESQSWARM COMMAND CENTRE")).toBeInTheDocument();
  });

  it("forces Firebase token refresh on 401 and redirects to login when 401 persists", async () => {
    const getIdTokenMock = vi.fn(async (forceRefresh?: boolean) =>
      forceRefresh ? "fresh-token-2" : "stale-token-1"
    );
    mockAuthState.currentUser = {
      uid: "uid-dispatcher-02",
      email: "ops@resqswarm.org",
      displayName: null,
      emailVerified: true,
      getIdToken: getIdTokenMock,
    };

    const authHeadersPerRequest: string[] = [];
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      const headers = new Headers(init?.headers);
      authHeadersPerRequest.push(headers.get("Authorization") ?? "");
      return new Response(JSON.stringify({ detail: "Token rejected" }), {
        status: 401,
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    // First hits 401 with stale-token-1, refreshes via getIdToken(true), retries with fresh-token-2,
    // and then signs out to LoginPage cleanly on persistent 401
    expect(await screen.findByText("RESQSWARM COMMAND CENTRE")).toBeInTheDocument();
    await waitFor(() => {
      expect(getIdTokenMock).toHaveBeenCalledWith(true);
      expect(signOutMock).toHaveBeenCalled();
    });
    expect(authHeadersPerRequest).toContain("Bearer stale-token-1");
    expect(authHeadersPerRequest).toContain("Bearer fresh-token-2");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /session expired or was rejected/i
    );
  });
});

# ResQSwarm

**Autonomous Emergency Response & Supply Chain Logistics Swarm**

> **Important Demonstration Notice:** The demonstration scenario uses fictional locations (*Riverbend Valley*, *Alderbrook Village*, *Pinehaven Settlement*, *Cedarford Crossing*), simulated vehicle positions, and seeded regional warehouse balances. ResQSwarm does **not** connect to live GPS hardware, verified real-world road closures, or real emergency dispatch agencies.

---

## 1. Project Overview

ResQSwarm is an emergency logistics coordination platform built to automate and audit disaster relief supply allocation and vehicle dispatch under changing weather and road-hazard conditions. Rather than exposing a generic chatbot, ResQSwarm coordinates six specialised software agents through typed Pydantic contracts over deterministic logistics, graph routing, and weather-risk engines.

## 2. Problem Statement

During floods, storms, and major infrastructure disruptions, emergency coordinators must rapidly reconcile fragmented information:
- Which settlements need urgent supplies and at what priority.
- Which regional depots have unreserved stock without breaching safety buffers.
- Which roads are verified closed or carry high flood risk.
- Which available vehicles meet payload weight, volume, and flood-clearance constraints.

Manual coordination under time pressure leads to double-allocated stock, infeasible routes, and poor operational visibility.

## 3. Proposed Solution

ResQSwarm replaces ad-hoc manual coordination with a deterministic multi-agent orchestration pipeline:
1. **Deterministic Business Engines** handle stock math, vehicle capacity matching, hazard-aware A\* routing, and weather-derived risk scoring.
2. **Six Specialised Agents & a Central Orchestrator** collaborate over typed Pydantic contracts, enforcing idempotency and saga compensation if a downstream dispatch step fails.
3. **Strict Data Provenance** labels every record as `DEMONSTRATION DATA`, `WEATHER-DERIVED RISK`, `VERIFIED ROAD CLOSURE`, `OPERATOR-REPORTED HAZARD`, `WEATHER OBSERVATION`, `WEATHER FORECAST`, or `SIMULATED VEHICLE LOCATION`.
4. **Optional Gemini API Enrichment** can summarize operational runs or interpret unstructured operator notes with strict schema validation, timeouts, and automatic deterministic fallbacks.

## 4. Architecture Diagram

```text
+-----------------------------------------------------------------------------+
|  React 18 + TypeScript + Tailwind CSS + Leaflet / OpenStreetMap SPA         |
|  - Command Centre | Disaster Map | Requests | Inventory | Fleet | Agents    |
+--------------------------------------+--------------------------------------+
                                       | HTTPS / REST (/api/v1/*)
                                       v
+-----------------------------------------------------------------------------+
|  FastAPI Backend (Python 3.11 + Uvicorn + Single-Container SPA Hosting)     |
|                                                                             |
|  Security & Boundary Layer                                                  |
|  - Mode Guard (demonstration vs fail-closed production)                     |
|  - Operator / Admin Auth (hmac.compare_digest) + Rate Limiter + Log Filter  |
|                                                                             |
|  Central Orchestrator (Idempotency Claim + WorkflowStateMachine + Saga)     |
|   ├── Agent 1: Disaster Monitoring  --> Open-Meteo Client + Risk Engine     |
|   ├── Agent 2: Supply & Inventory   --> Deterministic Allocation Engine     |
|   ├── Agent 3: Route Optimisation   --> Hazard-Aware A* Road Graph Engine   |
|   ├── Agent 4: Fleet Management     --> Payload & Flood-Clearance Matcher   |
|   ├── Agent 5: Relief Coordination  --> Safety & Constraint Cross-Validator |
|   └── Agent 6: Tracking & Reporting --> Trace Persistence & Lifecycle Guard |
+----------------------+---------------------------------+--------------------+
                       |                                 |
                       v                                 v
        +-----------------------------+     +--------------------------+
        | Persistence Layer           |     | Optional Gemini API      |
        | - In-Memory (Demo / Tests)  |     | (google-genai, disabled  |
        | - Firestore (Production)    |     |  by default w/ fallback) |
        +-----------------------------+     +--------------------------+
```

## 5. Technology Stack

- **Frontend:** React 18, TypeScript, Vite 6, Tailwind CSS v4, Leaflet + `react-leaflet`, Lucide Icons
- **Backend:** Python 3.11, FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, `httpx`
- **Persistence:** Thread-safe in-memory repositories (demo/tests) and Firebase Firestore (`google-cloud-firestore`) for production
- **External Weather:** Open-Meteo public forecast API (TTL-cached with offline demonstration fallback)
- **Optional AI:** Google Gen AI SDK (`google-genai`, `gemini-2.5-flash` configurable)
- **Container & Deployment Target:** Multi-stage Docker (`node:22-alpine` + `python:3.11-slim`), Google Cloud Run
- **Testing & Quality:** Pytest (`pytest`, `pytest-asyncio`), Ruff, Vitest, React Testing Library, `axe-core`

## 6. Six Specialised Agents & Responsibilities

1. **Disaster Monitoring Agent (`agent-1-disaster-monitoring`):** Fetches weather telemetry via `OpenMeteoClient` (or offline fallback), computes `weather_derived_risk`, and inventories verified road closures and hazards. Never claims weather data proves physical flooding or road safety.
2. **Supply & Inventory Agent (`agent-2-supply-inventory`):** Ranks eligible regional depots and computes deterministic item allocations without mutating stock until instructed by the orchestrator.
3. **Route Optimisation Agent (`agent-3-route-optimisation`):** Runs Python A\* over the road graph, hard-excluding blocked/verified-closed roads, penalizing caution/high-risk corridors, and surfacing alternative routes with mandatory safety disclaimers.
4. **Fleet Management Agent (`agent-4-fleet-management`):** Evaluates vehicle availability, weight/volume payload limits, and flood-clearance capability; excludes `maintenance` and assigned vehicles.
5. **Relief Coordination Agent (`agent-5-relief-coordination`):** Cross-validates upstream assessments, re-verifies route segments are unblocked, and approves or blocks execution.
6. **Tracking & Reporting Agent (`agent-6-tracking-reporting`):** Persists ordered `AgentActivity` traces (`sequence 1..6`), compiles operational summaries, and enforces delivery lifecycle state transitions (`verified_completion=True` required for `completed`).

## 7. Coordination Workflow

1. Operator submits a pending relief request (`POST /api/v1/relief-requests`) or selects an existing pending request and triggers **Coordinate Relief Swarm** (`POST /api/v1/coordination/runs` with `Idempotency-Key`).
2. `CentralOrchestrator` atomically claims the idempotency key (`InMemoryCoordinationRepository` lock or Firestore `@firestore.transactional` claim). Replays return the existing `CoordinationRunResult` without duplicating stock reservations or deliveries.
3. **Stage 1 (Concurrent):** Agents 1 and 2 run concurrently via `asyncio.gather`.
4. **Stage 2 (Sequential):** Agent 3 optimizes the route from the selected supplier depot to the village node; Agent 4 matches an eligible vehicle.
5. **Stage 3 (Validation):** Agent 5 verifies all constraints and safety rules.
6. **Stage 4 (Saga Execution & Compensation):** Reserves inventory, assigns the selected vehicle, creates a `DeliveryOrder` (`status=scheduled`), updates the request (`status=allocated`), and persists all 6 ordered traces via Agent 6. If dispatch fails after reservation, compensating rollback releases reserved stock and restores vehicle availability.

## 8. Interactive Map Functionality

Implemented with **Leaflet + OpenStreetMap** ([DisasterMapCanvas.tsx](file:///c:/ResQSwarm/frontend/src/components/map/DisasterMapCanvas.tsx)):
- Automatically fits bounds to active routes or network markers (`MapBoundsFitter`).
- Renders affected villages, regional depots, simulated vehicle locations, open/caution/high-risk/verified-blocked roads, selected A\* optimal route, and alternative feasible routes.
- Provides layer visibility checkboxes, detailed popups with provenance labels, a high-risk route warning banner, and a non-blank fallback notice if OpenStreetMap tiles are blocked offline.

## 9. Inventory & Fleet Management

- **Inventory Conservation:** Every stock record tracks `quantity_available` and `quantity_reserved` (`total = available + reserved`). Atomic reservations decrement `available` and increment `reserved` without creating, destroying, or allowing negative stock.
- **Command Centre KPIs:** Displays `Total Inventory = available + reserved` alongside explicit available and reserved breakdowns.
- **Fleet Integrity:** Only `available` vehicles within weight/volume limits and matching flood-clearance requirements are eligible; `maintenance` and `assigned` vehicles are never selected.

## 10. Security, Firebase Authentication & Data Provenance

- **Firebase Authentication (`resqswarm`):**
  - **Frontend:** Operators sign in via Firebase Email/Password authentication (`frontend/src/lib/firebase.ts`, `AuthContext.tsx`, `LoginPage.tsx`). All 7 command centre modules are protected behind an active authenticated Firebase session, and the header displays the authenticated operator's email plus a Sign Out control.
  - **API Authorization:** Every API mutation endpoint (`POST /api/v1/relief-requests`, `POST /api/v1/coordination/runs`, `POST /api/v1/coordination/interpret-notes`, `PATCH /api/v1/deliveries/{id}/tracking`) requires `Authorization: Bearer <Firebase_ID_Token>`. The frontend automatically attaches this token and forces a single token refresh (`getIdToken(true)`) on `401`, signing out cleanly on persistent `401`/`403`.
  - **Backend Verification:** FastAPI verifies Firebase ID tokens server-side via `firebase_admin.auth.verify_id_token(..., check_revoked=True)` inside `backend/app/core/firebase_auth.py` and extracts verified `uid`, `email`, `email_verified`, and `role` (`operator` or `admin`). Unauthenticated or spoofed `X-Operator-Id` requests are rejected (`401`).
  - **Administrative RBAC:** Privileged endpoints such as `POST /api/v1/demo/reset` require either a verified Firebase custom claim (`{ "admin": true }` -> `role="admin"`) or an explicitly configured `ADMIN_API_KEY` (and `ALLOW_DEMO_RESET=true` in `demonstration` mode only; non-admin operators receive `403`).
- **Firestore Security Rules (`firestore.rules`):**
  - All 11 operational collections (`emergencies`, `relief_requests`, `suppliers`, `inventory_items`, `inventory_stocks`, `vehicles`, `road_segments`, `delivery_orders`, `agent_activities`, `coordination_runs`, `idempotency_records`) explicitly deny direct client-side `read, write: if false`.
  - FastAPI accesses Firestore exclusively via the Google Cloud / Firebase Admin SDK using Application Default Credentials (ADC).
- **Environment Modes & Hardening:**
  - `APP_MODE=demonstration`: Loads seeded synthetic data in memory (unless `PERSISTENCE_BACKEND=firestore`) while still requiring verified Firebase ID tokens for mutations.
  - `APP_MODE=production`: **Fails closed** if `FIREBASE_PROJECT_ID` is unset; enforces Firestore persistence and `FIREBASE_CHECK_REVOKED=true`; forbids `ALLOW_DEMO_RESET=true`.
  - Explicit `CORS_ORIGINS` (no `*` wildcards), process-local sliding-window rate limiting (`InMemoryRateLimiter`), secret-redacting structured logging (`SecretRedactingFilter`), generic `500` error handler, dotfile/traversal protection on SPA static serving, and zero private keys or admin credentials in `VITE_*` variables or frontend bundles.

## 11. Firebase Setup, Local Startup & Cloud Run Readiness

### 1. Environment Configuration Templates
Never commit `.env`, `frontend/.env`, or any Firebase service-account JSON files.
- Backend root config: copy `.env.example` to `.env`:
  ```powershell
  Copy-Item .env.example .env
  ```
- Frontend Vite config: copy `frontend\.env.example` to `frontend\.env` and populate the public Firebase Web SDK values from Firebase Console (Project `resqswarm` -> Project Settings -> Your apps):
  ```ini
  VITE_API_BASE_URL=
  VITE_FIREBASE_API_KEY=<your-firebase-web-api-key>
  VITE_FIREBASE_AUTH_DOMAIN=resqswarm.firebaseapp.com
  VITE_FIREBASE_PROJECT_ID=resqswarm
  VITE_FIREBASE_STORAGE_BUCKET=resqswarm.firebasestorage.app
  VITE_FIREBASE_MESSAGING_SENDER_ID=<sender-id>
  VITE_FIREBASE_APP_ID=<web-app-id>
  ```
- Required Backend Environment Variables:
  - `FIREBASE_PROJECT_ID=resqswarm`
  - `FIREBASE_CHECK_REVOKED=true` (always enforced in `production`; only set `false` in `demonstration` mode if running locally without GCP ADC)
  - `APP_MODE=demonstration` (or `production`)
  - `PERSISTENCE_BACKEND=memory` (or `firestore`)
  - `CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`

### 2. Firebase Console & Application Default Credentials (ADC)
- **Authentication Setup:** Ensure **Email/Password** sign-in provider is enabled in Firebase Console (`Authentication -> Sign-in method`) for project `resqswarm`, and create operator test accounts under `Authentication -> Users`.
- **Optional Admin Custom Claim:** To grant an operator permission for `/api/v1/demo/reset` in demonstration mode without using `ADMIN_API_KEY`, set `{ "admin": true }` custom user claims via Firebase Admin SDK.
- **Local ADC:** Never store service-account JSON keys inside the repository. For local testing against Firestore or revocation checks, configure `gcloud auth application-default login` or set `GOOGLE_APPLICATION_CREDENTIALS` to a key file stored outside `C:\ResQSwarm`.
- **Deploying Firestore Security Rules:**
  ```powershell
  firebase deploy --only firestore:rules --project resqswarm
  ```

### 3. Local Backend & Frontend Startup
```powershell
# Backend (FastAPI)
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements-dev.txt
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --port 8000

# Frontend (React + Vite)
cd frontend
npm install
npm run dev
```
Sign in at `http://localhost:5173` using your Firebase Console operator Email/Password account to exercise live Firebase login and authenticated FastAPI coordination runs.

### 4. Local Docker Container & Cloud Run Deployment Expectations
When building the single-container SPA image, pass only public `VITE_FIREBASE_*` build arguments into Stage 1:
```powershell
docker build `
  --build-arg VITE_FIREBASE_API_KEY=... `
  --build-arg VITE_FIREBASE_AUTH_DOMAIN=resqswarm.firebaseapp.com `
  --build-arg VITE_FIREBASE_PROJECT_ID=resqswarm `
  --build-arg VITE_FIREBASE_APP_ID=... `
  -t resqswarm:local .
docker run --rm -p 8080:8080 -e APP_MODE=demonstration -e FIREBASE_PROJECT_ID=resqswarm resqswarm:local
```
On **Google Cloud Run** (`APP_MODE=production`):
- Attach a dedicated runtime service account (ADC is automatic—no JSON key file needed) with Cloud Datastore/Firestore access (`roles/datastore.user`).
- Set `APP_MODE=production`, `PERSISTENCE_BACKEND=firestore`, `FIREBASE_PROJECT_ID=resqswarm`, `FIREBASE_CHECK_REVOKED=true`, `CORS_ORIGINS=<cloud-run-url>`, and optional `GEMINI_API_KEY` via Cloud Run Secret Manager.

## 12. Testing & Linting Commands

- **Automated Unit/API Tests (Mocked Firebase Auth & Mocked Firestore):**
  Backend tests mock `firebase_admin.auth.verify_id_token` / `get_firebase_token_verifier` and frontend Vitest suites mock Firebase Auth (`firebase/auth`) so CI runs deterministically without external Firebase credentials.
- **Live End-to-End Auth Verification:** Requires populating `frontend/.env` with project `resqswarm` Web config and signing in with a real Firebase Email/Password user against running FastAPI (`FIREBASE_PROJECT_ID=resqswarm`).

```powershell
# Backend unit, agent, Firebase Auth, security, Firestore, Gemini, and API tests
backend\.venv\Scripts\python.exe -m pytest -v

# Backend linter
backend\.venv\Scripts\ruff.exe check backend

# Frontend TypeScript check, Vitest (+ AuthFlow & axe-core a11y), and production build
Set-Location frontend; npm run typecheck; npm test; npm run build
```

## 13. Demonstration Walkthrough (Screenshots Checklist)

1. **Firebase Operator Sign-In:** Unauthenticated visitors see the `RESQSWARM COMMAND CENTRE` login screen (`LoginPage`), invalid credentials surface accessible `role="alert"` feedback, and successful Email/Password sign-in unlocks the dashboard displaying the operator email in the top bar.
2. **Command Centre:** KPI cards (`Total Inventory`, `Pending Requests`, `Available Vehicles`, `Delivery Orders`), weather-derived risk card (showing cache/live/fallback badge + timestamp), and pending dispatch queue.
3. **Disaster Map:** Layered Leaflet view showing blocked bridges (`RS-04`, `RS-09`), high-risk corridors (`RS-03`, `RS-07`), highland detour (`RS-01 -> RS-06 -> RS-08`), and simulated vehicle badges.
4. **Swarm Coordination & AI Agent Activity:** Confirmation modal with stable `Idempotency-Key`, authenticated Bearer request, followed by all 6 ordered agent decision traces (`1..6`) and workflow vs. physical delivery status separation.
5. **Delivery Tracking:** Scheduled dispatches requiring explicit `Verified physical completion` confirmation before transitioning to `DELIVERED`.

## 14. Known Limitations

- **Simulated Demonstration Data:** All initial villages, depots, inventory counts, road conditions, and vehicle positions are synthetic demonstration data—not live GPS telemetry or verified field closures.
- **Mocked Auth/Firestore in Offline Automated Tests:** `pytest` mocks Firebase Admin SDK ID token verification (`test_firebase_auth.py`) and Firestore (`test_firestore_repositories.py`), and `vitest` mocks `firebase/auth` (`AuthFlow.test.tsx`); live end-to-end Firebase token exchange requires `frontend/.env` + hosted `resqswarm` project credentials or Firebase Emulator Suite.
- **Revocation Checks Without Local ADC:** `FIREBASE_CHECK_REVOKED=true` calls Firebase Identity Toolkit via Google ADC; local runs without `GOOGLE_APPLICATION_CREDENTIALS` / `gcloud` ADC require `FIREBASE_CHECK_REVOKED=false` in `demonstration` mode (never allowed in `production`).
- **Saga Scope:** Individual stock reservations and idempotency claims are transactional in Firestore; the multi-step `reserve -> assign vehicle -> create delivery -> update request` sequence uses best-effort saga compensation rather than a single cross-collection ACID transaction.
- **In-Progress Idempotency Recovery:** If a Cloud Run container crashes mid-execution while holding an `in_progress` idempotency claim (after failing to release in `except`), manual or TTL cleanup of stale `in_progress` markers in `idempotency_records` is needed.
- **Process-Local Rate Limiter:** `InMemoryRateLimiter` protects a single container instance; multi-replica Cloud Run deployments should pair it with Cloud Armor or Memorystore/Redis.

## 15. Future Improvements

- Add automated CI integration tests running against Firebase Local Emulator Suite (Auth Emulator + Firestore Emulator).
- Surface per-operator audit trails (`operator.uid` / `operator.email`) inside persisted `CoordinationRunRecord` and `DeliveryOrder` timelines.
- Add TTL expiration / stale-claim recovery for `idempotency_records` in `in_progress` state.
- Add multi-warehouse split-shipment orchestration and live webhook ingestion for field telemetry.

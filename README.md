# GridFault ⚡
### Intelligent Electricity Fault Detection & Localisation System

GridFault is a software engineering project built around one practical problem in electricity distribution: **when a power interruption happens, how can we pinpoint the most likely affected section of the network quickly?**

In a large Indian city, electricity distribution networks connect substations, feeders, transformers, and thousands of consumer meters. When an outage hits, figuring out *where* the problem actually is gets messy fast—especially when smart meters drop cellular signal, false alerts sneak in, or two separate faults happen around the same time.

I built GridFault to explore how graph algorithms, event processing, backend engineering, and a clear operations dashboard can make that job faster and easier to reason about.

> **Note:** GridFault is a **read-only decision-support prototype**, not a system that operates real electrical equipment. It runs on a synthetic Bengaluru-style distribution model and simulated outage events rather than a live utility connection.

---

## 🎯 What GridFault Does

Instead of just showing "power is out," GridFault looks at how the network is connected and helps answer five practical questions:

- Which customers (and critical loads like hospitals or water pumps) are experiencing an outage?
- Which network section is the most likely source of the problem?
- Which feeder, transformer, or common upstream junction is tied to the affected area?
- How confident is the system about its estimate—and *why*?
- Which maintenance crew can reach the site fastest?

---

## 💡 How I Approached the Problem

I model the electricity distribution network as a graph $G = (V, E)$:

- **Nodes ($V$)** represent substations, feeder breakers, junctions, distribution transformers (DTRs), and LT load sections (with attached smart meters).
- **Edges ($E$)** represent electrical connections—feeder lines, breakers, transformers, LT sections, and normally-open Ring Main Unit (RMU) tie switches.
- **Events** represent incoming smart-meter status reports (`LAST_GASP`, `POWER_OUT`, `VOLTAGE_OK`, `COMM_LOSS`), protection relay trips, voltage sags, and customer outage complaints.

When multiple meters go out, the engine traces them back through the active radial tree to find the common upstream section, then ranks candidate edges using the evidence available. The top-ranked section is presented as a **leading candidate to inspect first**—never a guaranteed fault location.

### Why naive scoring falls short (and how I fixed it)

If **Area B** loses power while **Area A** stays on, both Area B *and* its parent transformer/feeder cover 100% of the outage meters. A naive "percentage of affected meters downstream" formula lets the parent tie with—or beat—the real branch.

So GridFault scores each candidate edge with:

- **Outage Recall ($R$):** share of the outage cluster's meters located downstream of the edge.
- **Healthy-Meter Purity ($P$):** `out / (out + healthy)` downstream, penalizing over-broad upstream guesses.
- **F1 Topology Score:** harmonic mean of $R$ and $P$.
- **Unknown ≠ Healthy:** meters in `COMM_LOSS` or `PREPAID_DISCONNECT` are *excluded* from the healthy penalty (flaky signal shouldn't look like "power OK"), while lowering overall confidence honestly when many meters go silent.
- **Single-Phase Awareness:** if most affected meters share one phase (`R`, `Y`, or `B`), purity is checked within that phase so healthy phases on the same line don't throw off the ranking.
- **Specificity Tie-Breaker & Protection Evidence:** breaker trips / voltage sags boost support, and when scores are close, deeper (smaller blast-radius) sections win.

```text
Candidate Score =
    w1 * F1(Recall, Purity)
  + w2 * Telemetry Consistency (discounted for COMM_LOSS)
  + w3 * Protection / Relay Evidence
  + small depth tie-breaker
```

---

## 🏗️ System Architecture

Each part of the project has one clear job:

```text
             Simulated Smart Meters & Faults
                           |
                           v
              Event Ingestion API (FastAPI)
                           |
                           v
        EventBus (asyncio Queue / Redis Streams)
                           |
                           v
          Idempotent Dedup & Operational Cache
             |                             |
             v                             v
    SQLite WAL (Local Dev)        Graph Engine (Python ref
   / PostgreSQL + PostGIS DDL     or C++20 via pybind11)
             |                             |
             |                             v
             |                 Fault Localisation &
             |                 Dijkstra Crew Routing
             |                             |
             --------------  --------------
                           \/
               Incident Manager & WebSocket
                           |
                           v
         React + TypeScript + Leaflet Dashboard
```

### Main components

1. **Synthetic Grid & Fault Simulator (`backend/app/grid_generator.py`, `simulator.py`)** — Generates an East & South-East Bengaluru distribution network (2 substations, 6 feeders, 24 DTRs, 48 LT sections, 1,920 smart meters, 4 RMU tie switches, and 5 crew depots on a road graph) and injects 7 realistic scenarios: LT section fault, transformer outage, feeder trip, single-phase fault, concurrent faults, noisy 30% silent fault, and comms-loss storm.
2. **Graph Engine (`backend/app/graph_engine.py` & `engine_cpp/`)** — Implements Union-Find connected components, BFS spanning forest rooted at substations, Binary-Lifting LCA ($O(\log V)$), Euler tour (`tin`/`tout`), and Dijkstra shortest-travel-time routing. The C++20 version (`pybind11` + GoogleTest + microbenchmark) compiles automatically in Docker and GitHub Actions CI.
3. **Fault Localisation & Incident Service (`localisation.py`, `service.py`)** — Clusters simultaneous faults cleanly, ranks candidate edges with plain-English evidence, deduplicates retried events (`event_id` PK) and overlapping incidents (`dedup_key` UNIQUE + automatic superseding when a fault expands), and pushes live updates over WebSockets.
4. **Backend & Storage (`main.py`, `db.py`, `event_bus.py`, `sql/schema_postgres.sql`)** — FastAPI REST + WebSocket backend with an `EventBus` abstraction (in-memory queue locally, Redis Streams when `REDIS_URL` is configured). Local runs use SQLite WAL with zero external setup; `docker-compose.yml` also boots PostgreSQL 16 + PostGIS pre-loaded with the full partitioned DDL.
5. **Operations Dashboard (`frontend/`)** — Dark control-room React + TypeScript + Leaflet web app with 6 focused views and keyless map layers (Esri Dark Gray Canvas, Satellite, OpenStreetMap, and an offline Schematic grid).

---

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.13 + FastAPI | REST API, WebSocket stream, simulation, and orchestration |
| C++20 + pybind11 | High-speed graph kernel (`GridGraph`, LCA, Dijkstra, scorer) |
| React 18 + TypeScript + Vite | Multi-page operations dashboard |
| Leaflet | Interactive network maps (keyless Esri Dark / Satellite / OSM + Schematic) |
| Recharts | Power trend, outage analytics, and accuracy benchmark charts |
| SQLite WAL / PostgreSQL 16 + PostGIS | Local durable store + production spatial & partitioned SQL schema |
| Redis Streams | Event streaming bus (via `REDIS_URL` / Docker Compose) |
| Docker & GitHub Actions | Multi-stage container build + automated CI checks |
| Pytest & GoogleTest | Unit, localisation, API, and C++ graph tests |
| k6 | Batch event-ingestion load test script (`loadtest/k6_ingest.js`) |

---

## 🧠 Algorithms & Computer Science Concepts

| Concept | Where It Is Used |
|---|---|
| Graphs & Adjacency Lists | Modeling substations, feeders, DTRs, junctions, and road corridors |
| Union-Find (DSU) | Tracking energized connected components when tie switches/breakers change |
| BFS Spanning Forest | Rebuilding radial feeder trees cleanly after topology reconfiguration |
| Binary-Lifting LCA + Euler Tour | Finding the common upstream ancestor node in $O(\log V)$ |
| Dijkstra's Algorithm | Ranking maintenance crews by shortest urban road ETA |
| Priority Queue / Ranking | Ordering candidate fault sections and crew options |
| Hash Maps & Dedup Keys | $O(1)$ meter/equipment lookup and idempotent event ingestion |
| Subtree Clustering | Separating concurrent faults instead of blaming the substation |

---

## 🗄️ Database Design

The relational + spatial schema lives in [`sql/schema_postgres.sql`](sql/schema_postgres.sql) (mirrored locally in [`backend/app/db.py`](backend/app/db.py)):

| Table | Description |
|---|---|
| `topology_versions` | Tracks switch/breaker changes over time |
| `substations` / `feeders` / `transformers` | Core distribution assets |
| `network_nodes` / `network_edges` | Graph topology with PostGIS `POINT` / `LINESTRING` geometry |
| `smart_meters` | Phase (`R`/`Y`/`B`/`3P`), priority tier (`HOSPITAL`, `WATER_PUMP`, etc.), and latest status |
| `telemetry_events` | High-volume events table (monthly `RANGE` partitioning in Postgres + idempotent PK) |
| `incidents` | Correlated outages with unique `dedup_key`, `topology_version_id`, and lifecycle timestamps |
| `fault_candidates` | Ranked candidate edges with score breakdown and plain-English reasons |
| `maintenance_teams` / `assignments` | Crew depots, availability, and Dijkstra dispatch history |

---

## 🌍 Data Sources & Inspiration

GridFault currently runs on a **synthetic Bengaluru-style network** so anyone can run it locally without private utility credentials. Useful public references for extending it further include:

- **IEEE Distribution Test Feeders** — standard distribution topology models: https://cmte.ieee.org/pes-testfeeders/
- **OpenDSS** — distribution simulation and synthetic scenario generation: https://opendss.epri.com/
- **Electricity Supply Monitoring Initiative (ESMI)** — real-world supply-quality context in India: https://www.watchyourpower.org/
- **OpenStreetMap & Esri Dark Gray Basemap** — geographic map layers (no API key required): https://www.openstreetmap.org/

> **Important:** Public map data does not show real electrical connectivity. All simulated lines, transformers, and outage events are clearly separated from real utility infrastructure.

---

## 🖥️ Dashboard Views

1. **Dashboard** — KPI cards (feeders, transformers, smart meters, live grid health %), mini network overview map with glowing possible-fault marker, recent activity timeline, grid health arc gauge, 24h power flow trend, feeder status bars, and top affected areas.
2. **Grid Map** — Full-screen interactive Leaflet map with layer checkboxes (substations, transformers, meter sections, feeders/ties, faults/crew route, crew depots) and 4 keyless basemap styles (Dark Canvas, Satellite, Street Map, Schematic).
3. **Incidents** — Active incident hero banners, ranked candidate sections with Recall/Purity/F1 breakdown and plain-English evidence, one-click Dijkstra crew dispatch, audit timeline, incident history, and idempotent telemetry stream.
4. **Analytics** — Outage trend, fault-cause breakdown, live feeder performance bars, grid health trend *(historical curves are labeled as synthetic baselines)*, plus the **live Localisation Accuracy Benchmark** runner.
5. **Reports** — Live document preview and real downloadable CSV exports (`Incident Report`, `Grid Health Summary`, `Benchmark CSV`).
6. **Settings** — System info, notification preferences (stored locally), live **Topology Switches** (toggle RMU tie switches & breakers and watch `topology_version_id` increment), and scoring weight sliders.

---

## 📊 Evaluation & Verified Results

I tested GridFault locally on the synthetic Bengaluru grid (**2 substations, 6 feeders, 24 DTRs, 48 LT sections, 1,920 smart meters**):

- **Backend tests (`pytest`):** `10 passed` (graph engine, localisation edge cases, API lifecycle, idempotency, evaluation suite).
- **Frontend build (`tsc && vite build`):** strict TypeScript check and production bundle pass cleanly.
- **400-scenario stress benchmark** (`python-ref` engine, `false_alarm_rate=0.15`, `seed=77`):

| `COMM_LOSS` Rate | Scenarios | Top-1 Accuracy | Top-3 Accuracy | MRR | Avg Confidence (Hit) | Comms-Storm False Alarms | Avg Latency | p95 Latency |
|---|---|---|---|---|---|---|---|---|
| 0% | 100 | 100.0% | 100.0% | 1.000 | 90.4% | 0 / 5 | 2.95 ms | 6.00 ms |
| 20% | 100 | 100.0% | 100.0% | 1.000 | 83.6% | 0 / 5 | 2.45 ms | 3.69 ms |
| 40% | 100 | 100.0% | 100.0% | 1.000 | 76.8% | 0 / 5 | 2.32 ms | 3.41 ms |
| 50% | 100 | 100.0% | 100.0% | 1.000 | 73.3% | 0 / 5 | 2.31 ms | 3.35 ms |

> **Honest note:** Near-100% synthetic Top-1 accuracy happens because the model knows the true radial topology with no stale GIS records, rooftop-solar backfeed, or correlated cell-tower outages. Notice how confidence intentionally drops (`90.4% → 73.3%`) as silent meters rise, surfacing an uncertainty warning whenever `COMM_LOSS ≥ 25%`.

---

## ▶️ Running Locally

### Option 1: Local Dev (No Docker required)

```powershell
# Windows: starts FastAPI (port 8000) and Vite React dashboard (port 5173)
.\scripts\start_dev.ps1
```

Or run each service manually:

```powershell
# Create venv & install backend packages
python -m venv .venv
.\.venv\Scripts\pip.exe install -r backend\requirements.txt

# Start backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --port 8000

# In a second terminal: start frontend
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` for the dashboard and `http://127.0.0.1:8000/docs` for the OpenAPI docs.

Run the Python test suite:

```powershell
.\.venv\Scripts\pytest.exe backend\tests -v
```

### Option 2: Docker Compose (C++20 Engine + Redis Streams + PostgreSQL/PostGIS)

```bash
docker compose up --build
```

The backend Dockerfile compiles `engine_cpp` with CMake + `pybind11`, runs GoogleTest (`ctest`), switches the runtime badge to `cpp20-pybind11`, connects to Redis Streams, and boots PostgreSQL 16 + PostGIS with `sql/schema_postgres.sql`. *(The FastAPI runtime currently persists to SQLite WAL inside the container volume until the `psycopg`/PostGIS adapter is wired in.)*

### Optional: k6 Load Test

```bash
k6 run loadtest/k6_ingest.js
```

---

## 🚀 Development Roadmap

- [x] Synthetic Bengaluru distribution network generator (substations, feeders, DTRs, LT sections, meters, RMU tie switches, crew road graph)
- [x] Python reference graph engine (Union-Find, BFS forest, Binary-Lifting LCA, Dijkstra)
- [x] Fault localisation with healthy-meter penalty, `COMM_LOSS` handling, single-phase purity, and concurrent fault clustering
- [x] FastAPI REST + WebSocket backend with idempotent event ingestion and incident superseding
- [x] Automated evaluation harness (Top-1, Top-3, MRR, calibration, latency)
- [x] React + TypeScript + Leaflet 6-page operations dashboard + CSV report exports
- [x] C++20 `pybind11` engine, GoogleTest suite, microbenchmark, PostgreSQL/PostGIS DDL, Docker Compose, k6 script, and GitHub Actions CI
- [x] Pytest unit & API integration tests
- [ ] Wire a `psycopg` + PostGIS repository adapter so FastAPI writes directly to PostgreSQL
- [ ] Add Python vs. C++20 end-to-end latency/memory benchmarks at 20k and 50k smart meters
- [ ] Load IEEE test-feeder CSV topologies and OpenDSS scenarios
- [ ] Add harder noise scenarios (stale GIS topology mismatches and rooftop-solar backfeed)

---

## 📌 Project Information

- **Project:** GridFault
- **Domain:** Smart Grid / Electricity Distribution (India-focused read-only prototype)
- **Category:** Software Engineering, Graph Algorithms & Backend Systems
- **Languages:** Python, C++20, TypeScript, SQL
- **Status:** Working Prototype (Phase 1 complete, Phase 2 C++20 & PostGIS integration in progress)

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .cpp_bridge import active_engine_name
from .event_bus import create_event_bus
from .schemas import (
    AssignTeamIn,
    BatchEventsIn,
    CrewDepotOut,
    EvalReportOut,
    EvalRunIn,
    IncidentOut,
    IngestResultOut,
    MeterEventRecordOut,
    MeterStatusSummaryOut,
    SimulationResultOut,
    SimulationScenarioIn,
    SwitchToggleIn,
    TelemetryEventIn,
    TopologySummaryOut,
    UpdateIncidentStatusIn,
)
from .service import GridFaultService


def create_app(db_path: Optional[str] = None) -> FastAPI:
    state: dict[str, GridFaultService] = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        bus = await create_event_bus()
        state["service"] = GridFaultService(db_path=db_path, event_bus=bus)
        yield
        await bus.close()
        state["service"].db.close()

    app = FastAPI(
        title="GridFault API",
        version=settings.version,
        description=(
            "Read-only power distribution outage detection, graph-based fault localisation, "
            "and crew dispatch decision-support API (synthetic Bengaluru-style grid)."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def svc() -> GridFaultService:
        return state["service"]

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.version,
            "engine": active_engine_name(),
            "bus": svc().event_bus.backend_name,
        }

    @app.get("/api/topology", response_model=TopologySummaryOut)
    async def get_topology() -> TopologySummaryOut:
        return svc().get_topology()

    @app.get("/api/summary", response_model=MeterStatusSummaryOut)
    async def get_summary() -> MeterStatusSummaryOut:
        return svc().get_summary()

    @app.get("/api/teams", response_model=list[CrewDepotOut])
    async def get_teams() -> list[CrewDepotOut]:
        return svc().get_teams()

    @app.get("/api/incidents", response_model=list[IncidentOut])
    async def list_incidents(status: Optional[str] = Query(default="ALL")) -> list[IncidentOut]:
        return svc().get_incidents(status=status)

    @app.get("/api/incidents/{incident_id}", response_model=IncidentOut)
    async def get_incident(incident_id: str) -> IncidentOut:
        inc = svc().get_incident(incident_id)
        if not inc:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
        return inc

    @app.post("/api/incidents/{incident_id}/assign", response_model=IncidentOut)
    async def assign_team(incident_id: str, body: AssignTeamIn) -> IncidentOut:
        try:
            return svc().assign_team(incident_id, body.team_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/incidents/{incident_id}/status", response_model=IncidentOut)
    async def update_incident_status(incident_id: str, body: UpdateIncidentStatusIn) -> IncidentOut:
        try:
            return svc().update_incident_status(incident_id, body.status, body.note)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/events", response_model=IngestResultOut)
    async def ingest_single_event(ev: TelemetryEventIn) -> IngestResultOut:
        return await svc().ingest_events([ev])

    @app.post("/api/events/batch", response_model=IngestResultOut)
    async def ingest_batch_events(body: BatchEventsIn) -> IngestResultOut:
        return await svc().ingest_events(body.events)

    @app.get("/api/events/recent", response_model=list[MeterEventRecordOut])
    async def recent_events(limit: int = Query(default=60, ge=1, le=500)) -> list[MeterEventRecordOut]:
        return [MeterEventRecordOut(**r) for r in svc().get_recent_events(limit=limit)]

    @app.get("/api/meters/sample")
    async def sample_meters(
        node_id: Optional[str] = Query(default=None),
        limit: int = Query(default=60, ge=1, le=200),
    ) -> list[dict]:
        return svc().get_sample_meters(node_id=node_id, limit=limit)

    @app.post("/api/topology/switches/{edge_id}", response_model=TopologySummaryOut)
    async def toggle_switch(edge_id: str, body: SwitchToggleIn) -> TopologySummaryOut:
        try:
            return svc().toggle_switch(edge_id, body.switch_state)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/simulate", response_model=SimulationResultOut)
    async def simulate(body: SimulationScenarioIn) -> SimulationResultOut:
        return await svc().simulate(body)

    @app.post("/api/reset", response_model=MeterStatusSummaryOut)
    async def reset_grid() -> MeterStatusSummaryOut:
        return svc().reset_grid()

    @app.post("/api/evaluate", response_model=EvalReportOut)
    async def evaluate(body: EvalRunIn) -> EvalReportOut:
        return svc().evaluate(body)

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        await ws.accept()
        q = svc().register_ws()
        try:
            # Send initial snapshot immediately upon connect
            await ws.send_json(
                {
                    "type": "state_update",
                    "data": {
                        "summary": svc().get_summary().model_dump(),
                        "incidents": [i.model_dump() for i in svc().get_incidents()],
                    },
                }
            )
            while True:
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=20.0)
                    await ws.send_text(msg)
                except asyncio.TimeoutError:
                    await ws.send_json({"type": "ping"})
        except WebSocketDisconnect:
            pass
        finally:
            svc().unregister_ws(q)

    return app


app = create_app()

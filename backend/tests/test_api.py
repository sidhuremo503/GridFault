from fastapi.testclient import TestClient

from app.main import create_app


def test_full_api_lifecycle_and_idempotency(tmp_path) -> None:
    db_file = str(tmp_path / "test_gridfault.db")
    app = create_app(db_path=db_file)
    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        topo = client.get("/api/topology")
        assert topo.status_code == 200
        tjson = topo.json()
        assert len(tjson["substations"]) == 2
        assert len(tjson["feeders"]) == 6
        assert tjson["total_meters"] == 1920

        # Duplicate event idempotency check
        ev = {
            "event_id": "DEDUP-TEST-001",
            "event_type": "COMM_LOSS",
            "meter_id": "SM-00001",
            "source": "SMART_METER",
        }
        r1 = client.post("/api/events", json=ev)
        r2 = client.post("/api/events", json=ev)
        assert r1.json()["accepted"] == 1
        assert r2.json()["accepted"] == 0
        assert r2.json()["duplicates_ignored"] == 1

        # Simulate transformer outage
        sim = client.post(
            "/api/simulate",
            json={
                "scenario": "TRANSFORMER_FAULT",
                "target_edge_id": "E-DTR-IND-1B",
                "comm_loss_rate": 0.1,
                "false_alarm_rate": 0.02,
                "seed": 42,
            },
        )
        assert sim.status_code == 200
        sjson = sim.json()
        assert sjson["hit_top1"] is True
        assert len(sjson["incidents"]) >= 1
        inc = sjson["incidents"][0]
        assert inc["priority"] == "CRITICAL"  # CMH Hospital belt has hospital priority load!

        # Auto-assign best crew via Dijkstra
        assigned = client.post(f"/api/incidents/{inc['id']}/assign", json={})
        assert assigned.status_code == 200
        ajson = assigned.json()
        assert ajson["status"] == "ASSIGNED"
        assert ajson["dispatch_route"]["eta_minutes"] > 0

        # Resolve incident
        resolved = client.post(
            f"/api/incidents/{inc['id']}/status",
            json={"status": "RESOLVED", "note": "Cable jumper replaced"},
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "RESOLVED"

        # Toggle tie switch -> bumps topology version
        before_ver = client.get("/api/topology").json()["topology_version_id"]
        tog = client.post("/api/topology/switches/TIE-RMU-1", json={"switch_state": "CLOSED"})
        assert tog.status_code == 200
        assert tog.json()["topology_version_id"] == before_ver + 1

        # Evaluation suite
        ev_res = client.post(
            "/api/evaluate",
            json={"scenarios_per_noise": 15, "noise_levels": [0.0, 0.1], "seed": 99},
        )
        assert ev_res.status_code == 200
        report = ev_res.json()
        assert report["buckets"][0]["top1_accuracy"] >= 0.80
        assert report["buckets"][0]["false_positive_incidents"] == 0

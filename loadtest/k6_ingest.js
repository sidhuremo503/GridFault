import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  stages: [
    { duration: "15s", target: 10 },
    { duration: "30s", target: 25 },
    { duration: "10s", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<250"],
  },
};

const BASE = __ENV.GRIDFAULT_URL || "http://localhost:8000";

export default function () {
  const runId = `${__VU}-${__ITER}-${Date.now()}`;
  const events = Array.from({ length: 20 }, (_, i) => {
    const meterNum = String(((i + __ITER * 7) % 1920) + 1).padStart(5, "0");
    return {
      event_id: `K6-${runId}-${i}`,
      event_type: i % 10 === 0 ? "COMM_LOSS" : "VOLTAGE_OK",
      meter_id: `SM-${meterNum}`,
      source: "SMART_METER",
    };
  });

  const res = http.post(
    `${BASE}/api/events/batch`,
    JSON.stringify({ events }),
    { headers: { "Content-Type": "application/json" } }
  );
  check(res, {
    "status is 200": (r) => r.status === 200,
    "accepted events > 0": (r) => JSON.parse(r.body).accepted > 0,
  });
  sleep(0.2);
}

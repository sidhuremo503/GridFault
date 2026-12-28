from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_name: str = "GridFault"
    version: str = "0.1.0"
    database_url: str = os.getenv("DATABASE_URL", "")
    sqlite_path: str = os.getenv("SQLITE_PATH", os.path.join(os.path.dirname(__file__), "..", "gridfault.db"))
    redis_url: str = os.getenv("REDIS_URL", "")
    redis_stream_key: str = os.getenv("REDIS_STREAM_KEY", "gridfault:events")
    stale_after_seconds: int = int(os.getenv("STALE_AFTER_SECONDS", "600"))
    event_window_seconds: int = int(os.getenv("EVENT_WINDOW_SECONDS", "300"))
    default_w_topology: float = float(os.getenv("WEIGHT_TOPOLOGY", "0.60"))
    default_w_telemetry: float = float(os.getenv("WEIGHT_TELEMETRY", "0.20"))
    default_w_protection: float = float(os.getenv("WEIGHT_PROTECTION", "0.20"))
    grid_seed: int = int(os.getenv("GRID_SEED", "42"))
    meters_per_section: int = int(os.getenv("METERS_PER_SECTION", "40"))


settings = Settings()

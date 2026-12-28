from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Literal, Optional

from .schemas import EdgeType, NodeType, Phase, PriorityTier, SwitchState


@dataclass(frozen=True)
class Substation:
    id: str
    name: str
    code: str
    voltage_kv: float
    lat: float
    lng: float


@dataclass(frozen=True)
class Feeder:
    id: str
    substation_id: str
    name: str
    color: str


@dataclass(frozen=True)
class Transformer:
    id: str
    feeder_id: str
    node_id: str
    name: str
    capacity_kva: int
    lat: float
    lng: float


@dataclass(frozen=True)
class GridNode:
    id: str
    label: str
    node_type: NodeType
    feeder_id: Optional[str]
    area_name: str
    lat: float
    lng: float


@dataclass(frozen=True)
class GridEdge:
    id: str
    label: str
    source_node: str
    target_node: str
    feeder_id: str
    edge_type: EdgeType
    switch_state: SwitchState
    length_m: float


@dataclass(frozen=True)
class SmartMeter:
    id: str
    network_node_id: str
    feeder_id: str
    customer_area: str
    phase: Phase
    priority_tier: PriorityTier
    meter_number: str


@dataclass(frozen=True)
class CrewTeam:
    id: str
    team_name: str
    zone: str
    lat: float
    lng: float
    road_node_id: str


@dataclass(frozen=True)
class RoadNode:
    id: str
    lat: float
    lng: float
    label: str


@dataclass(frozen=True)
class RoadEdge:
    source: str
    target: str
    distance_km: float
    travel_min: float


@dataclass
class SyntheticGrid:
    city_label: str
    substations: list[Substation]
    feeders: list[Feeder]
    transformers: list[Transformer]
    nodes: list[GridNode]
    edges: list[GridEdge]
    meters: list[SmartMeter]
    teams: list[CrewTeam]
    road_nodes: list[RoadNode]
    road_edges: list[RoadEdge]
    grid_node_to_road_node: dict[str, str]


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


# Curated feeder definitions across East & South-East Bengaluru (synthetic layout)
_FEEDER_SPECS = [
    {
        "sub_id": "SUB-IND",
        "id": "F-IND-1",
        "name": "Indiranagar 100ft Rd",
        "color": "#22d3ee",
        "junctions": [
            ("CMH Road Junc", 12.9786, 77.6408),
            ("12th Main Junc", 12.9710, 77.6492),
        ],
        "dtrs": [
            ("DTR-IND-1A", "Defence Colony East", 500, 12.9822, 77.6458, 0, ["DefCol Block A", "DefCol Block B"]),
            ("DTR-IND-1B", "CMH Hospital Belt", 630, 12.9798, 77.6345, 0, ["CMH North", "Michaelpalya"]),
            ("DTR-IND-1C", "HAL 2nd Stage", 500, 12.9688, 77.6442, 1, ["HAL 100ft West", "12th Main South"]),
            ("DTR-IND-1D", "New Thippasandra", 400, 12.9725, 77.6552, 1, ["Thippasandra N", "Thippasandra S"]),
        ],
    },
    {
        "sub_id": "SUB-IND",
        "id": "F-IND-2",
        "name": "Domlur – Ulsoor",
        "color": "#a78bfa",
        "junctions": [
            ("Ulsoor Metro Junc", 12.9765, 77.6285),
            ("Domlur Flyover Junc", 12.9620, 77.6368),
        ],
        "dtrs": [
            ("DTR-IND-2A", "Ulsoor Lake South", 400, 12.9810, 77.6228, 0, ["Ulsoor Bazaar", "Cambridge Layout"]),
            ("DTR-IND-2B", "Jogupalya Main", 500, 12.9728, 77.6265, 0, ["Jogupalya East", "Murphy Town"]),
            ("DTR-IND-2C", "Domlur Stage 1", 500, 12.9612, 77.6422, 1, ["Domlur Old Rd", "ESI Colony"]),
            ("DTR-IND-2D", "EGL Service Rd", 630, 12.9545, 77.6388, 1, ["Amarjyoti West", "Challaghatta"]),
        ],
    },
    {
        "sub_id": "SUB-IND",
        "id": "F-IND-3",
        "name": "CV Raman – JB Nagar",
        "color": "#60a5fa",
        "junctions": [
            ("JB Nagar Junc", 12.9652, 77.6578),
            ("CV Raman Ngr Junc", 12.9845, 77.6612),
        ],
        "dtrs": [
            ("DTR-IND-3A", "JB Nagar 2nd Cr", 500, 12.9615, 77.6552, 0, ["JB Nagar East", "LIC Colony"]),
            ("DTR-IND-3B", "Kodihalli Main", 400, 12.9600, 77.6498, 0, ["Kodihalli N", "Kodihalli S"]),
            ("DTR-IND-3C", "CV Raman East", 630, 12.9868, 77.6672, 1, ["DRDO Township", "Kaggadasapura W"]),
            ("DTR-IND-3D", "GM Palya", 400, 12.9792, 77.6645, 1, ["GM Palya N", "Benniganahalli"]),
        ],
    },
    {
        "sub_id": "SUB-KRM",
        "id": "F-KRM-1",
        "name": "Koramangala 4th–6th Blk",
        "color": "#34d399",
        "junctions": [
            ("Sony World Junc", 12.9362, 77.6295),
            ("80ft Rd 6th Blk Junc", 12.9398, 77.6192),
        ],
        "dtrs": [
            ("DTR-KRM-1A", "Koramangala 4th Blk", 630, 12.9338, 77.6292, 0, ["4th Blk West", "4th Blk Park"]),
            ("DTR-KRM-1B", "ST Bed Layout", 500, 12.9310, 77.6348, 0, ["ST Bed North", "ST Bed South"]),
            ("DTR-KRM-1C", "Koramangala 6th Blk", 500, 12.9428, 77.6175, 1, ["6th Blk Club", "Koramangala 5th"]),
            ("DTR-KRM-1D", "Koramangala 8th Blk", 400, 12.9445, 77.6248, 1, ["8th Blk Main", "NGV Gate"]),
        ],
    },
    {
        "sub_id": "SUB-KRM",
        "id": "F-KRM-2",
        "name": "Ejipura – Viveknagar",
        "color": "#fbbf24",
        "junctions": [
            ("Ejipura Signal Junc", 12.9440, 77.6320),
            ("Viveknagar Junc", 12.9502, 77.6215),
        ],
        "dtrs": [
            ("DTR-KRM-2A", "Ejipura Main", 500, 12.9422, 77.6368, 0, ["Ejipura East", "Gowda Muniswamy"]),
            ("DTR-KRM-2B", "Srinivagilu", 400, 12.9398, 77.6395, 0, ["Srinivagilu N", "Srinivagilu S"]),
            ("DTR-KRM-2C", "Viveknagar East", 500, 12.9532, 77.6238, 1, ["Viveknagar Bus", "Austin Town E"]),
            ("DTR-KRM-2D", "Neelasandra", 400, 12.9510, 77.6152, 1, ["Neelasandra N", "Neelasandra S"]),
        ],
    },
    {
        "sub_id": "SUB-KRM",
        "id": "F-KRM-3",
        "name": "HSR Sector 1–2",
        "color": "#fb7185",
        "junctions": [
            ("Silk Board North Junc", 12.9228, 77.6258),
            ("27th Main HSR Junc", 12.9145, 77.6410),
        ],
        "dtrs": [
            ("DTR-KRM-3A", "Koramangala 1st Blk", 500, 12.9278, 77.6328, 0, ["1st Blk Main", "Wipro Park Belt"]),
            ("DTR-KRM-3B", "Madiwala East", 400, 12.9212, 77.6205, 0, ["Madiwala Market", "BTM Gate"]),
            ("DTR-KRM-3C", "HSR Sector 1", 630, 12.9165, 77.6478, 1, ["HSR Sec 1 N", "Agara Lake Rd"]),
            ("DTR-KRM-3D", "HSR Sector 2", 500, 12.9102, 77.6402, 1, ["HSR 27th Main", "Parangi Palya"]),
        ],
    },
]


def _make_section_offset(base_lat: float, base_lng: float, idx: int) -> tuple[float, float]:
    # Deterministic spread around transformer so LT sections never overlap on map
    angle = -0.75 if idx == 0 else 0.95
    dist_lat = 0.0027 * math.sin(angle) + (0.0011 if idx == 0 else -0.0011)
    dist_lng = 0.0032 * math.cos(angle)
    return round(base_lat + dist_lat, 6), round(base_lng + dist_lng, 6)


def generate_bengaluru_grid(seed: int = 42, meters_per_section: int = 40) -> SyntheticGrid:
    rng = random.Random(seed)

    substations = [
        Substation(
            id="SUB-IND",
            name="Indiranagar 66/11kV Station",
            code="IND-66",
            voltage_kv=66.0,
            lat=12.9719,
            lng=77.6412,
        ),
        Substation(
            id="SUB-KRM",
            name="Koramangala 66/11kV Station",
            code="KRM-66",
            voltage_kv=66.0,
            lat=12.9352,
            lng=77.6245,
        ),
    ]
    sub_by_id = {s.id: s for s in substations}

    feeders: list[Feeder] = []
    transformers: list[Transformer] = []
    nodes: list[GridNode] = []
    edges: list[GridEdge] = []
    meters: list[SmartMeter] = []

    for sub in substations:
        nodes.append(
            GridNode(
                id=sub.id,
                label=sub.name,
                node_type="SUBSTATION",
                feeder_id=None,
                area_name=sub.name.split(" ")[0],
                lat=sub.lat,
                lng=sub.lng,
            )
        )

    meter_seq = 1
    phases: list[Phase] = ["R", "Y", "B"]

    for f_idx, fspec in enumerate(_FEEDER_SPECS):
        sub = sub_by_id[fspec["sub_id"]]
        feeder_id = fspec["id"]
        feeders.append(
            Feeder(
                id=feeder_id,
                substation_id=sub.id,
                name=fspec["name"],
                color=fspec["color"],
            )
        )

        # Offset feeder breaker slightly away from substation hub
        angle = (f_idx % 3) * 2.1 - 1.5
        br_lat = round(sub.lat + 0.0020 * math.sin(angle), 6)
        br_lng = round(sub.lng + 0.0022 * math.cos(angle), 6)
        br_node_id = f"BRK-{feeder_id}"
        nodes.append(
            GridNode(
                id=br_node_id,
                label=f"{feeder_id} Feeder Breaker",
                node_type="FEEDER_BREAKER",
                feeder_id=feeder_id,
                area_name=fspec["name"],
                lat=br_lat,
                lng=br_lng,
            )
        )
        edges.append(
            GridEdge(
                id=f"E-BRK-{feeder_id}",
                label=f"{sub.code} → {feeder_id} Breaker",
                source_node=sub.id,
                target_node=br_node_id,
                feeder_id=feeder_id,
                edge_type="BREAKER",
                switch_state="CLOSED",
                length_m=round(haversine_m(sub.lat, sub.lng, br_lat, br_lng), 1),
            )
        )

        junc_nodes: list[GridNode] = []
        for j_idx, (j_name, j_lat, j_lng) in enumerate(fspec["junctions"]):
            j_id = f"JNC-{feeder_id}-{j_idx + 1}"
            j_node = GridNode(
                id=j_id,
                label=j_name,
                node_type="JUNCTION",
                feeder_id=feeder_id,
                area_name=j_name,
                lat=j_lat,
                lng=j_lng,
            )
            nodes.append(j_node)
            junc_nodes.append(j_node)
            parent_id = br_node_id if j_idx == 0 else junc_nodes[j_idx - 1].id
            parent_lat = br_lat if j_idx == 0 else junc_nodes[j_idx - 1].lat
            parent_lng = br_lng if j_idx == 0 else junc_nodes[j_idx - 1].lng
            edges.append(
                GridEdge(
                    id=f"E-FDR-{feeder_id}-J{j_idx + 1}",
                    label=f"{feeder_id} Trunk → {j_name}",
                    source_node=parent_id,
                    target_node=j_id,
                    feeder_id=feeder_id,
                    edge_type="FEEDER_LINE",
                    switch_state="CLOSED",
                    length_m=round(haversine_m(parent_lat, parent_lng, j_lat, j_lng), 1),
                )
            )

        for d_idx, (dtr_id, dtr_area, cap_kva, d_lat, d_lng, j_idx, sec_names) in enumerate(fspec["dtrs"]):
            j_parent = junc_nodes[j_idx]
            dtr_node_id = f"N-{dtr_id}"
            nodes.append(
                GridNode(
                    id=dtr_node_id,
                    label=f"{dtr_id} ({cap_kva}kVA)",
                    node_type="TRANSFORMER",
                    feeder_id=feeder_id,
                    area_name=dtr_area,
                    lat=d_lat,
                    lng=d_lng,
                )
            )
            transformers.append(
                Transformer(
                    id=dtr_id,
                    feeder_id=feeder_id,
                    node_id=dtr_node_id,
                    name=f"{dtr_area} DTR",
                    capacity_kva=cap_kva,
                    lat=d_lat,
                    lng=d_lng,
                )
            )
            edges.append(
                GridEdge(
                    id=f"E-{dtr_id}",
                    label=f"{j_parent.label} → {dtr_id}",
                    source_node=j_parent.id,
                    target_node=dtr_node_id,
                    feeder_id=feeder_id,
                    edge_type="TRANSFORMER",
                    switch_state="CLOSED",
                    length_m=round(haversine_m(j_parent.lat, j_parent.lng, d_lat, d_lng), 1),
                )
            )

            for s_idx, sec_name in enumerate(sec_names):
                s_lat, s_lng = _make_section_offset(d_lat, d_lng, s_idx)
                sec_suffix = "A" if s_idx == 0 else "B"
                sec_node_id = f"SEC-{dtr_id}-{sec_suffix}"
                nodes.append(
                    GridNode(
                        id=sec_node_id,
                        label=f"{sec_name} (LT)",
                        node_type="SECTION_LOAD",
                        feeder_id=feeder_id,
                        area_name=sec_name,
                        lat=s_lat,
                        lng=s_lng,
                    )
                )
                edges.append(
                    GridEdge(
                        id=f"E-SEC-{dtr_id}-{sec_suffix}",
                        label=f"{dtr_id} → {sec_name}",
                        source_node=dtr_node_id,
                        target_node=sec_node_id,
                        feeder_id=feeder_id,
                        edge_type="LT_SECTION",
                        switch_state="CLOSED",
                        length_m=round(haversine_m(d_lat, d_lng, s_lat, s_lng), 1),
                    )
                )

                # Create smart meters distributed across R/Y/B + occasional 3P commercial/critical
                has_hospital = ("Hospital" in dtr_area and s_idx == 0) or (dtr_id in {"DTR-KRM-1C", "DTR-KRM-3C"} and s_idx == 0)
                has_water_pump = d_idx % 2 == 1 and s_idx == 1
                for m_i in range(meters_per_section):
                    if m_i == 0 and has_hospital:
                        tier: PriorityTier = "HOSPITAL"
                        phase: Phase = "3P"
                    elif m_i == 1 and has_water_pump:
                        tier = "WATER_PUMP"
                        phase = "3P"
                    elif m_i % 9 == 0:
                        tier = "COMMERCIAL"
                        phase = "3P" if rng.random() < 0.35 else phases[m_i % 3]
                    else:
                        tier = "RESIDENTIAL"
                        phase = phases[m_i % 3]

                    meter_id = f"SM-{meter_seq:05d}"
                    meters.append(
                        SmartMeter(
                            id=meter_id,
                            network_node_id=sec_node_id,
                            feeder_id=feeder_id,
                            customer_area=sec_name,
                            phase=phase,
                            priority_tier=tier,
                            meter_number=f"BLR-{feeder_id}-{meter_seq:05d}",
                        )
                    )
                    meter_seq += 1

    # Add normally-OPEN RMU tie switches between adjacent feeders for topology reconfiguration demos
    tie_pairs = [
        ("TIE-RMU-1", "RMU Tie: Indiranagar ↔ Domlur", "N-DTR-IND-1B", "N-DTR-IND-2B", "F-IND-1"),
        ("TIE-RMU-2", "RMU Tie: Domlur ↔ Ejipura", "N-DTR-IND-2D", "N-DTR-KRM-2C", "F-IND-2"),
        ("TIE-RMU-3", "RMU Tie: JB Nagar ↔ Indiranagar", "N-DTR-IND-3B", "N-DTR-IND-1C", "F-IND-3"),
        ("TIE-RMU-4", "RMU Tie: Koramangala ↔ HSR", "N-DTR-KRM-1B", "N-DTR-KRM-3A", "F-KRM-1"),
    ]
    node_by_id = {n.id: n for n in nodes}
    for tid, tlabel, u, v, fid in tie_pairs:
        nu, nv = node_by_id[u], node_by_id[v]
        edges.append(
            GridEdge(
                id=tid,
                label=tlabel,
                source_node=u,
                target_node=v,
                feeder_id=fid,
                edge_type="TIE_SWITCH",
                switch_state="OPEN",
                length_m=round(haversine_m(nu.lat, nu.lng, nv.lat, nv.lng), 1),
            )
        )

    # Build a realistic road graph connecting maintenance crew depots to grid nodes for Dijkstra routing
    road_nodes: list[RoadNode] = []
    grid_node_to_road_node: dict[str, str] = {}

    for gn in nodes:
        rn_id = f"RN-{gn.id}"
        road_nodes.append(RoadNode(id=rn_id, lat=gn.lat, lng=gn.lng, label=gn.label))
        grid_node_to_road_node[gn.id] = rn_id

    depot_specs = [
        ("TEAM-IND", "Indiranagar Rapid Crew", "Indiranagar", 12.9760, 77.6480),
        ("TEAM-ULS", "Ulsoor Substation Crew", "Ulsoor", 12.9825, 77.6195),
        ("TEAM-KRM", "Koramangala Response Unit", "Koramangala", 12.9332, 77.6200),
        ("TEAM-EJP", "Domlur–Ejipura Mobile Team", "Domlur", 12.9525, 77.6320),
        ("TEAM-HSR", "HSR Sector 2 Field Crew", "HSR Layout", 12.9158, 77.6355),
    ]
    teams: list[CrewTeam] = []
    for tid, tname, zone, tlat, tlng in depot_specs:
        rn_id = f"RN-{tid}"
        road_nodes.append(RoadNode(id=rn_id, lat=tlat, lng=tlng, label=f"{tname} Depot"))
        teams.append(CrewTeam(id=tid, team_name=tname, zone=zone, lat=tlat, lng=tlng, road_node_id=rn_id))

    # Connect each road node to its 4 nearest neighbors + along actual electrical corridors
    # Tortuosity + Bengaluru traffic factor gives realistic ETA minutes.
    road_edges_map: dict[tuple[str, str], RoadEdge] = {}

    def add_road_edge(a: RoadNode, b: RoadNode) -> None:
        if a.id == b.id:
            return
        key = (a.id, b.id) if a.id < b.id else (b.id, a.id)
        if key in road_edges_map:
            return
        straight_km = haversine_m(a.lat, a.lng, b.lat, b.lng) / 1000.0
        road_km = straight_km * rng.uniform(1.18, 1.38)
        # Avg urban crew van speed 22–30 km/h + slight congestion jitter near Silk Board / Sony World
        avg_speed_kmh = rng.uniform(22.0, 29.0)
        if min(a.lat, b.lat) < 12.928 or (12.933 < (a.lat + b.lat) / 2 < 12.942 and (a.lng + b.lng) / 2 < 77.633):
            avg_speed_kmh *= 0.80
        travel_min = max(0.8, (road_km / avg_speed_kmh) * 60.0)
        road_edges_map[key] = RoadEdge(
            source=a.id,
            target=b.id,
            distance_km=round(road_km, 2),
            travel_min=round(travel_min, 1),
        )

    rn_by_id = {rn.id: rn for rn in road_nodes}
    for e in edges:
        add_road_edge(rn_by_id[grid_node_to_road_node[e.source_node]], rn_by_id[grid_node_to_road_node[e.target_node]])

    for rn in road_nodes:
        neighbors = sorted(
            (other for other in road_nodes if other.id != rn.id),
            key=lambda other: haversine_m(rn.lat, rn.lng, other.lat, other.lng),
        )[:4]
        for nb in neighbors:
            add_road_edge(rn, nb)

    return SyntheticGrid(
        city_label="Bengaluru East & South-East (Synthetic BESCOM-style Grid)",
        substations=substations,
        feeders=feeders,
        transformers=transformers,
        nodes=nodes,
        edges=edges,
        meters=meters,
        teams=teams,
        road_nodes=road_nodes,
        road_edges=list(road_edges_map.values()),
        grid_node_to_road_node=grid_node_to_road_node,
    )

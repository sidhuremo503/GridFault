from app.graph_engine import GridGraphEngine, UnionFind
from app.grid_generator import generate_bengaluru_grid


def test_union_find_components() -> None:
    uf = UnionFind(["A", "B", "C", "D"])
    assert not uf.connected("A", "B")
    uf.union("A", "B")
    uf.union("B", "C")
    assert uf.connected("A", "C")
    assert not uf.connected("A", "D")


def test_binary_lifting_lca_on_bengaluru_grid() -> None:
    grid = generate_bengaluru_grid(seed=42, meters_per_section=20)
    g = GridGraphEngine(
        nodes=grid.nodes,
        edges=grid.edges,
        road_nodes=grid.road_nodes,
        road_edges=grid.road_edges,
        grid_node_to_road_node=grid.grid_node_to_road_node,
    )
    # Two LT sections under the same DTR should share that DTR node as LCA
    assert g.lca("SEC-DTR-IND-1A-A", "SEC-DTR-IND-1A-B") == "N-DTR-IND-1A"
    # Two sections on different DTRs under same junction should share junction
    assert g.lca("SEC-DTR-IND-1A-A", "SEC-DTR-IND-1B-B") == "JNC-F-IND-1-1"
    # Two sections on different substations have no common ancestor
    assert g.lca("SEC-DTR-IND-1A-A", "SEC-DTR-KRM-1A-A") is None


def test_tie_switch_and_breaker_reconfiguration() -> None:
    grid = generate_bengaluru_grid(seed=42, meters_per_section=10)
    # Open Indiranagar-1 breaker while keeping tie switch open -> isolated branch
    sw = {e.id: e.switch_state for e in grid.edges}
    sw["E-BRK-F-IND-1"] = "OPEN"
    g_open = GridGraphEngine(grid.nodes, grid.edges, switch_states=sw)
    assert not g_open.is_energized("N-DTR-IND-1B")

    # Close RMU tie switch TIE-RMU-1 (links DTR-IND-1B to DTR-IND-2B on healthy feeder F-IND-2)
    sw["TIE-RMU-1"] = "CLOSED"
    g_tie = GridGraphEngine(grid.nodes, grid.edges, switch_states=sw)
    assert g_tie.is_energized("N-DTR-IND-1B")
    assert g_tie.effective_feeder["N-DTR-IND-1B"] == "F-IND-2"


def test_dijkstra_crew_route_exists() -> None:
    grid = generate_bengaluru_grid(seed=42, meters_per_section=10)
    g = GridGraphEngine(
        nodes=grid.nodes,
        edges=grid.edges,
        road_nodes=grid.road_nodes,
        road_edges=grid.road_edges,
        grid_node_to_road_node=grid.grid_node_to_road_node,
    )
    team = grid.teams[0]
    route = g.shortest_route(team.road_node_id, "SEC-DTR-IND-1A-A")
    assert route is not None
    assert route.distance_km > 0
    assert route.eta_minutes > 0
    assert len(route.coords) >= 2

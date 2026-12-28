from __future__ import annotations

import heapq
import math
from collections import deque
from dataclasses import dataclass
from typing import Optional

from .grid_generator import GridEdge, GridNode, RoadEdge, RoadNode


class UnionFind:
    """Disjoint Set Union with path compression and union by rank."""

    def __init__(self, elements: list[str]) -> None:
        self._parent: dict[str, str] = {e: e for e in elements}
        self._rank: dict[str, int] = {e: 0 for e in elements}

    def find(self, x: str) -> str:
        root = x
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[x] != root:
            nxt = self._parent[x]
            self._parent[x] = root
            x = nxt
        return root

    def union(self, a: str, b: str) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self._rank[ra] < self._rank[rb]:
            ra, rb = rb, ra
        self._parent[rb] = ra
        if self._rank[ra] == self._rank[rb]:
            self._rank[ra] += 1
        return True

    def connected(self, a: str, b: str) -> bool:
        return self.find(a) == self.find(b)


@dataclass
class DijkstraRoute:
    distance_km: float
    eta_minutes: float
    node_path: list[str]
    coords: list[list[float]]


class GridGraphEngine:
    """
    Pure-Python reference graph engine mirroring engine_cpp/include/grid_graph.hpp.

    Algorithms included:
      - Union-Find connected components across CLOSED edges
      - BFS spanning forest rooted at SUBSTATION nodes (safe with RMU tie switches)
      - Euler tour (tin/tout) + Binary-Lifting LCA in O(log V)
      - Dijkstra shortest-travel-time crew routing over the city road graph
    """

    def __init__(
        self,
        nodes: list[GridNode],
        edges: list[GridEdge],
        switch_states: Optional[dict[str, str]] = None,
        road_nodes: Optional[list[RoadNode]] = None,
        road_edges: Optional[list[RoadEdge]] = None,
        grid_node_to_road_node: Optional[dict[str, str]] = None,
    ) -> None:
        self.nodes: dict[str, GridNode] = {n.id: n for n in nodes}
        self.edges: dict[str, GridEdge] = {e.id: e for e in edges}
        self.switch_states: dict[str, str] = {
            e.id: (switch_states.get(e.id, e.switch_state) if switch_states else e.switch_state)
            for e in edges
        }
        self.substations: list[str] = [n.id for n in nodes if n.node_type == "SUBSTATION"]

        # Undirected adjacency over CLOSED edges
        self.adj: dict[str, list[tuple[str, str]]] = {n.id: [] for n in nodes}
        self.uf = UnionFind([n.id for n in nodes])
        for e in edges:
            if self.switch_states[e.id] == "CLOSED":
                self.adj[e.source_node].append((e.target_node, e.id))
                self.adj[e.target_node].append((e.source_node, e.id))
                self.uf.union(e.source_node, e.target_node)

        # Build rooted spanning forest starting from substations (radial operation snapshot)
        self.root_of: dict[str, str] = {}
        self.parent: dict[str, Optional[str]] = {}
        self.parent_edge: dict[str, Optional[str]] = {}
        self.depth: dict[str, int] = {}
        self.children: dict[str, list[str]] = {n.id: [] for n in nodes}
        self.active_tree_edges: set[str] = set()
        self.max_depth: int = 1

        # Also preserve original directed ordering as tie-breaker so radial feeds stay deterministic
        for sub_id in sorted(self.substations):
            if sub_id in self.root_of:
                continue
            q = deque([sub_id])
            self.root_of[sub_id] = sub_id
            self.parent[sub_id] = None
            self.parent_edge[sub_id] = None
            self.depth[sub_id] = 0
            while q:
                u = q.popleft()
                neighbors = sorted(
                    self.adj[u],
                    key=lambda item: (
                        0 if self.edges[item[1]].source_node == u else 1,
                        item[1],
                    ),
                )
                for v, eid in neighbors:
                    if v not in self.root_of:
                        self.root_of[v] = sub_id
                        self.parent[v] = u
                        self.parent_edge[v] = eid
                        self.depth[v] = self.depth[u] + 1
                        self.max_depth = max(self.max_depth, self.depth[v])
                        self.children[u].append(v)
                        self.active_tree_edges.add(eid)
                        q.append(v)

        # Precompute subtree Euler tour (iterative DFS to stay stack-safe at large scale)
        self.tin: dict[str, int] = {}
        self.tout: dict[str, int] = {}
        self.subtree_nodes_order: list[str] = []
        timer = 0
        for sub_id in sorted(self.substations):
            if self.root_of.get(sub_id) != sub_id:
                continue
            stack: list[tuple[str, bool]] = [(sub_id, False)]
            while stack:
                u, exiting = stack.pop()
                if exiting:
                    self.tout[u] = timer
                else:
                    self.tin[u] = timer
                    self.subtree_nodes_order.append(u)
                    timer += 1
                    stack.append((u, True))
                    for ch in reversed(self.children[u]):
                        stack.append((ch, False))

        # Binary-lifting table for O(log V) LCA queries
        self.log_n = max(1, math.ceil(math.log2(max(2, len(nodes)))))
        self.up: dict[str, list[Optional[str]]] = {}
        for nid in self.subtree_nodes_order:
            ancestors: list[Optional[str]] = [self.parent[nid]]
            for k in range(1, self.log_n):
                prev = ancestors[k - 1]
                ancestors.append(self.up[prev][k - 1] if prev is not None and prev in self.up else None)
            self.up[nid] = ancestors

        # Build node-to-feeder mapping using effective parent edge (reflects tie-switch reconfig)
        self.effective_feeder: dict[str, Optional[str]] = {}
        for nid in self.subtree_nodes_order:
            pe = self.parent_edge.get(nid)
            if self.nodes[nid].node_type == "SUBSTATION":
                self.effective_feeder[nid] = None
            elif pe and self.edges[pe].edge_type == "BREAKER":
                self.effective_feeder[nid] = self.edges[pe].feeder_id
            else:
                p = self.parent.get(nid)
                self.effective_feeder[nid] = self.effective_feeder.get(p) if p else self.nodes[nid].feeder_id

        # Road graph for Dijkstra crew dispatch routing
        self._road_nodes: dict[str, RoadNode] = {rn.id: rn for rn in (road_nodes or [])}
        self._road_adj: dict[str, list[tuple[str, float, float]]] = {
            rn.id: [] for rn in (road_nodes or [])
        }
        for re in (road_edges or []):
            self._road_adj[re.source].append((re.target, re.travel_min, re.distance_km))
            self._road_adj[re.target].append((re.source, re.travel_min, re.distance_km))
        self.grid_node_to_road_node = grid_node_to_road_node or {}

    def is_energized(self, node_id: str) -> bool:
        return node_id in self.root_of

    def connected_component_id(self, node_id: str) -> str:
        return self.uf.find(node_id)

    def is_ancestor(self, u: str, v: str) -> bool:
        if u not in self.tin or v not in self.tin:
            return False
        return self.tin[u] <= self.tin[v] and self.tout[v] <= self.tout[u]

    def lca(self, u: str, v: str) -> Optional[str]:
        if u not in self.root_of or v not in self.root_of:
            return None
        if self.root_of[u] != self.root_of[v]:
            return None
        if self.depth[u] < self.depth[v]:
            u, v = v, u
        diff = self.depth[u] - self.depth[v]
        for k in range(self.log_n):
            if diff & (1 << k):
                nxt = self.up[u][k]
                if nxt is None:
                    break
                u = nxt
        if u == v:
            return u
        for k in range(self.log_n - 1, -1, -1):
            if self.up[u][k] != self.up[v][k]:
                au, av = self.up[u][k], self.up[v][k]
                if au is not None and av is not None:
                    u, v = au, av
        return self.parent[u]

    def lca_many(self, node_ids: list[str]) -> Optional[str]:
        energized = [n for n in node_ids if n in self.root_of]
        if not energized:
            return None
        acc = energized[0]
        for nid in energized[1:]:
            res = self.lca(acc, nid)
            if res is None:
                return None
            acc = res
        return acc

    def downstream_nodes(self, edge_id: str) -> list[str]:
        edge = self.edges[edge_id]
        if edge_id not in self.active_tree_edges:
            return []
        child = edge.target_node if self.parent.get(edge.target_node) == edge.source_node else edge.source_node
        out: list[str] = []
        stack = [child]
        while stack:
            u = stack.pop()
            out.append(u)
            stack.extend(self.children[u])
        return out

    def edge_child_node(self, edge_id: str) -> Optional[str]:
        if edge_id not in self.active_tree_edges:
            return None
        e = self.edges[edge_id]
        if self.parent.get(e.target_node) == e.source_node:
            return e.target_node
        if self.parent.get(e.source_node) == e.target_node:
            return e.source_node
        return None

    def shortest_route(self, start_road_node: str, target_grid_node: str) -> Optional[DijkstraRoute]:
        goal = self.grid_node_to_road_node.get(target_grid_node)
        if not goal or start_road_node not in self._road_adj or goal not in self._road_adj:
            return None
        if start_road_node == goal:
            rn = self._road_nodes[goal]
            return DijkstraRoute(0.0, 0.0, [goal], [[rn.lat, rn.lng]])

        dist: dict[str, float] = {start_road_node: 0.0}
        km_so_far: dict[str, float] = {start_road_node: 0.0}
        prev: dict[str, Optional[str]] = {start_road_node: None}
        pq: list[tuple[float, str]] = [(0.0, start_road_node)]

        while pq:
            cost, u = heapq.heappop(pq)
            if cost > dist.get(u, math.inf):
                continue
            if u == goal:
                break
            for v, travel_min, seg_km in self._road_adj[u]:
                ncost = cost + travel_min
                if ncost < dist.get(v, math.inf):
                    dist[v] = ncost
                    km_so_far[v] = km_so_far[u] + seg_km
                    prev[v] = u
                    heapq.heappush(pq, (ncost, v))

        if goal not in dist:
            return None

        path: list[str] = []
        cur: Optional[str] = goal
        while cur is not None:
            path.append(cur)
            cur = prev[cur]
        path.reverse()
        coords = [[self._road_nodes[nid].lat, self._road_nodes[nid].lng] for nid in path]
        return DijkstraRoute(
            distance_km=round(km_so_far[goal], 2),
            eta_minutes=round(dist[goal], 1),
            node_path=path,
            coords=coords,
        )

    def bfs_reachable(self, start_node: str) -> set[str]:
        if start_node not in self.adj:
            return set()
        seen = {start_node}
        q = deque([start_node])
        while q:
            u = q.popleft()
            for v, _ in self.adj[u]:
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        return seen

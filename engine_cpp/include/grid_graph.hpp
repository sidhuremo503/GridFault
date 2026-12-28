#pragma once

#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

namespace gridfault {

class UnionFind {
public:
    explicit UnionFind(int n);
    int find(int x);
    bool unite(int a, int b);
    bool connected(int a, int b);

private:
    std::vector<int> parent_;
    std::vector<int> rank_;
};

struct RouteResult {
    bool found = false;
    double distance_km = 0.0;
    double eta_minutes = 0.0;
    std::vector<int> node_path;
};

struct EdgeSpec {
    int id = 0;
    int source = 0;
    int target = 0;
    bool closed = true;
};

struct RoadEdgeSpec {
    int source = 0;
    int target = 0;
    double travel_min = 0.0;
    double distance_km = 0.0;
};

class GridGraph {
public:
    GridGraph(int num_nodes, const std::vector<EdgeSpec>& edges, const std::vector<int>& substations);

    bool is_energized(int node) const;
    int component_root(int node);
    int depth(int node) const;
    int lca(int u, int v) const;
    int lca_many(const std::vector<int>& nodes) const;
    std::vector<int> downstream_nodes(int root_node) const;

    static double score_candidate(
        double recall,
        double precision,
        double telemetry_consistency,
        double protection_support,
        double depth_norm,
        double w_topology,
        double w_telemetry,
        double w_protection
    );

    static RouteResult dijkstra_route(
        int num_road_nodes,
        const std::vector<RoadEdgeSpec>& road_edges,
        int start_node,
        int goal_node
    );

private:
    int n_;
    int log_n_;
    UnionFind uf_;
    std::vector<std::vector<int>> children_;
    std::vector<int> root_of_;
    std::vector<int> parent_;
    std::vector<int> depth_;
    std::vector<std::vector<int>> up_;
};

} // namespace gridfault

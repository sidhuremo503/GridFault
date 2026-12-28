#include "grid_graph.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <queue>
#include <stack>

namespace gridfault {

UnionFind::UnionFind(int n) : parent_(n), rank_(n, 0) {
    for (int i = 0; i < n; ++i) {
        parent_[i] = i;
    }
}

int UnionFind::find(int x) {
    int root = x;
    while (parent_[root] != root) {
        root = parent_[root];
    }
    while (parent_[x] != root) {
        int next = parent_[x];
        parent_[x] = root;
        x = next;
    }
    return root;
}

bool UnionFind::unite(int a, int b) {
    int ra = find(a);
    int rb = find(b);
    if (ra == rb) {
        return false;
    }
    if (rank_[ra] < rank_[rb]) {
        std::swap(ra, rb);
    }
    parent_[rb] = ra;
    if (rank_[ra] == rank_[rb]) {
        ++rank_[ra];
    }
    return true;
}

bool UnionFind::connected(int a, int b) {
    return find(a) == find(b);
}

GridGraph::GridGraph(int num_nodes, const std::vector<EdgeSpec>& edges, const std::vector<int>& substations)
    : n_(num_nodes),
      log_n_(std::max(1, static_cast<int>(std::ceil(std::log2(std::max(2, num_nodes)))))),
      uf_(num_nodes),
      children_(num_nodes),
      root_of_(num_nodes, -1),
      parent_(num_nodes, -1),
      depth_(num_nodes, 0),
      up_(num_nodes, std::vector<int>(log_n_, -1)) {
    std::vector<std::vector<int>> adj(num_nodes);
    for (const auto& e : edges) {
        if (!e.closed) {
            continue;
        }
        if (e.source < 0 || e.source >= num_nodes || e.target < 0 || e.target >= num_nodes) {
            continue;
        }
        adj[e.source].push_back(e.target);
        adj[e.target].push_back(e.source);
        uf_.unite(e.source, e.target);
    }

    // BFS spanning forest rooted at substations
    std::queue<int> q;
    for (int sub : substations) {
        if (sub < 0 || sub >= num_nodes || root_of_[sub] != -1) {
            continue;
        }
        root_of_[sub] = sub;
        parent_[sub] = -1;
        depth_[sub] = 0;
        q.push(sub);
        while (!q.empty()) {
            int u = q.front();
            q.pop();
            for (int v : adj[u]) {
                if (root_of_[v] == -1) {
                    root_of_[v] = sub;
                    parent_[v] = u;
                    depth_[v] = depth_[u] + 1;
                    children_[u].push_back(v);
                    up_[v][0] = u;
                    q.push(v);
                }
            }
        }
    }

    // Build Binary-Lifting table
    for (int k = 1; k < log_n_; ++k) {
        for (int v = 0; v < num_nodes; ++v) {
            int mid = up_[v][k - 1];
            up_[v][k] = (mid != -1) ? up_[mid][k - 1] : -1;
        }
    }
}

bool GridGraph::is_energized(int node) const {
    return node >= 0 && node < n_ && root_of_[node] != -1;
}

int GridGraph::component_root(int node) {
    return uf_.find(node);
}

int GridGraph::depth(int node) const {
    return depth_[node];
}

int GridGraph::lca(int u, int v) const {
    if (!is_energized(u) || !is_energized(v)) {
        return -1;
    }
    if (root_of_[u] != root_of_[v]) {
        return -1;
    }
    if (depth_[u] < depth_[v]) {
        std::swap(u, v);
    }
    int diff = depth_[u] - depth_[v];
    for (int k = 0; k < log_n_; ++k) {
        if (diff & (1 << k)) {
            u = up_[u][k];
        }
    }
    if (u == v) {
        return u;
    }
    for (int k = log_n_ - 1; k >= 0; --k) {
        if (up_[u][k] != up_[v][k]) {
            u = up_[u][k];
            v = up_[v][k];
        }
    }
    return parent_[u];
}

int GridGraph::lca_many(const std::vector<int>& nodes) const {
    int acc = -1;
    for (int node : nodes) {
        if (!is_energized(node)) {
            continue;
        }
        if (acc == -1) {
            acc = node;
        } else {
            acc = lca(acc, node);
            if (acc == -1) {
                return -1;
            }
        }
    }
    return acc;
}

std::vector<int> GridGraph::downstream_nodes(int root_node) const {
    std::vector<int> out;
    if (root_node < 0 || root_node >= n_) {
        return out;
    }
    std::stack<int> st;
    st.push(root_node);
    while (!st.empty()) {
        int u = st.top();
        st.pop();
        out.push_back(u);
        for (int ch : children_[u]) {
            st.push(ch);
        }
    }
    return out;
}

double GridGraph::score_candidate(
    double recall,
    double precision,
    double telemetry_consistency,
    double protection_support,
    double depth_norm,
    double w_topology,
    double w_telemetry,
    double w_protection
) {
    double f1 = (recall + precision) > 0.0 ? (2.0 * recall * precision / (recall + precision)) : 0.0;
    return w_topology * f1
         + w_telemetry * telemetry_consistency
         + w_protection * protection_support
         + 0.025 * depth_norm;
}

RouteResult GridGraph::dijkstra_route(
    int num_road_nodes,
    const std::vector<RoadEdgeSpec>& road_edges,
    int start_node,
    int goal_node
) {
    RouteResult res;
    if (start_node < 0 || start_node >= num_road_nodes || goal_node < 0 || goal_node >= num_road_nodes) {
        return res;
    }
    std::vector<std::vector<std::pair<int, std::pair<double, double>>>> adj(num_road_nodes);
    for (const auto& re : road_edges) {
        adj[re.source].push_back({re.target, {re.travel_min, re.distance_km}});
        adj[re.target].push_back({re.source, {re.travel_min, re.distance_km}});
    }

    const double INF = std::numeric_limits<double>::infinity();
    std::vector<double> dist(num_road_nodes, INF);
    std::vector<double> km(num_road_nodes, 0.0);
    std::vector<int> prev(num_road_nodes, -1);

    using PQItem = std::pair<double, int>;
    std::priority_queue<PQItem, std::vector<PQItem>, std::greater<PQItem>> pq;
    dist[start_node] = 0.0;
    pq.push({0.0, start_node});

    while (!pq.empty()) {
        auto [cost, u] = pq.top();
        pq.pop();
        if (cost > dist[u]) {
            continue;
        }
        if (u == goal_node) {
            break;
        }
        for (const auto& [v, w] : adj[u]) {
            double nc = cost + w.first;
            if (nc < dist[v]) {
                dist[v] = nc;
                km[v] = km[u] + w.second;
                prev[v] = u;
                pq.push({nc, v});
            }
        }
    }

    if (!std::isfinite(dist[goal_node])) {
        return res;
    }
    res.found = true;
    res.eta_minutes = dist[goal_node];
    res.distance_km = km[goal_node];
    for (int cur = goal_node; cur != -1; cur = prev[cur]) {
        res.node_path.push_back(cur);
    }
    std::reverse(res.node_path.begin(), res.node_path.end());
    return res;
}

} // namespace gridfault

#include <chrono>
#include <iostream>
#include <vector>

#include "grid_graph.hpp"

using namespace gridfault;

int main() {
    for (int sections : {500, 2000, 5000}) {
        int nodes = 1 + sections * 2;
        std::vector<EdgeSpec> edges;
        edges.reserve(nodes);
        int id = 0;
        for (int i = 1; i <= sections; ++i) {
            edges.push_back({id++, 0, i, true});
            edges.push_back({id++, i, sections + i, true});
        }
        auto t0 = std::chrono::steady_clock::now();
        GridGraph g(nodes, edges, {0});
        double acc = 0.0;
        for (int i = 1; i < sections; i += 2) {
            acc += g.lca(sections + i, sections + i + 1);
        }
        auto t1 = std::chrono::steady_clock::now();
        double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
        std::cout << "nodes=" << nodes << " build+lca_ms=" << ms << " checksum=" << acc << "\n";
    }
    return 0;
}

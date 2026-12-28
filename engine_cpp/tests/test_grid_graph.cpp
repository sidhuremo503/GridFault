#include <gtest/gtest.h>

#include "grid_graph.hpp"

using namespace gridfault;

TEST(GridGraphTest, BinaryLiftingLCA) {
    // 0 (sub) -> 1 (breaker) -> 2 (dtr) -> {3, 4}; 1 -> 5 (dtr2) -> 6
    std::vector<EdgeSpec> edges = {
        {0, 0, 1, true},
        {1, 1, 2, true},
        {2, 2, 3, true},
        {3, 2, 4, true},
        {4, 1, 5, true},
        {5, 5, 6, true},
    };
    GridGraph g(7, edges, {0});
    EXPECT_EQ(g.lca(3, 4), 2);
    EXPECT_EQ(g.lca(3, 6), 1);
    EXPECT_EQ(g.lca_many({3, 4, 6}), 1);
    EXPECT_EQ(g.depth(4), 3);
}

TEST(GridGraphTest, OpenBreakerDeenergizesBranch) {
    std::vector<EdgeSpec> edges = {
        {0, 0, 1, false},
        {1, 1, 2, true},
    };
    GridGraph g(3, edges, {0});
    EXPECT_TRUE(g.is_energized(0));
    EXPECT_FALSE(g.is_energized(1));
    EXPECT_FALSE(g.is_energized(2));
    EXPECT_EQ(g.component_root(1), g.component_root(2));
}

TEST(GridGraphTest, HealthyPenaltyBeatsAncestor) {
    double area_b = GridGraph::score_candidate(1.0, 1.0, 1.0, 0.25, 1.0, 0.60, 0.20, 0.20);
    double dtr_parent = GridGraph::score_candidate(1.0, 0.5, 0.5, 0.25, 0.75, 0.60, 0.20, 0.20);
    EXPECT_GT(area_b, dtr_parent);
}

TEST(GridGraphTest, DijkstraShortestTravelTime) {
    std::vector<RoadEdgeSpec> roads = {
        {0, 1, 10.0, 4.0},
        {0, 2, 3.0, 1.5},
        {2, 1, 4.0, 2.0},
    };
    auto r = GridGraph::dijkstra_route(3, roads, 0, 1);
    ASSERT_TRUE(r.found);
    EXPECT_DOUBLE_EQ(r.eta_minutes, 7.0);
    EXPECT_EQ(r.node_path.size(), 3u);
}

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "grid_graph.hpp"

namespace py = pybind11;
using namespace gridfault;

PYBIND11_MODULE(gridfault_cpp, m) {
    m.doc() = "GridFault C++20 graph engine (Union-Find, Binary-Lifting LCA, Dijkstra, Fault Scorer)";

    py::class_<EdgeSpec>(m, "EdgeSpec")
        .def(py::init<>())
        .def_readwrite("id", &EdgeSpec::id)
        .def_readwrite("source", &EdgeSpec::source)
        .def_readwrite("target", &EdgeSpec::target)
        .def_readwrite("closed", &EdgeSpec::closed);

    py::class_<RoadEdgeSpec>(m, "RoadEdgeSpec")
        .def(py::init<>())
        .def_readwrite("source", &RoadEdgeSpec::source)
        .def_readwrite("target", &RoadEdgeSpec::target)
        .def_readwrite("travel_min", &RoadEdgeSpec::travel_min)
        .def_readwrite("distance_km", &RoadEdgeSpec::distance_km);

    py::class_<RouteResult>(m, "RouteResult")
        .def_readonly("found", &RouteResult::found)
        .def_readonly("distance_km", &RouteResult::distance_km)
        .def_readonly("eta_minutes", &RouteResult::eta_minutes)
        .def_readonly("node_path", &RouteResult::node_path);

    py::class_<GridGraph>(m, "GridGraph")
        .def(py::init<int, const std::vector<EdgeSpec>&, const std::vector<int>&>())
        .def("is_energized", &GridGraph::is_energized)
        .def("component_root", &GridGraph::component_root)
        .def("depth", &GridGraph::depth)
        .def("lca", &GridGraph::lca)
        .def("lca_many", &GridGraph::lca_many)
        .def("downstream_nodes", &GridGraph::downstream_nodes);

    m.def(
        "score_candidate",
        &GridGraph::score_candidate,
        py::arg("recall"),
        py::arg("precision"),
        py::arg("telemetry_consistency"),
        py::arg("protection_support"),
        py::arg("depth_norm"),
        py::arg("w_topology"),
        py::arg("w_telemetry"),
        py::arg("w_protection")
    );

    m.def("dijkstra_route", &GridGraph::dijkstra_route);
}

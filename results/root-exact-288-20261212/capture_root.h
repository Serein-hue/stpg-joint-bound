#pragma once

#include "Algorithm/graph_algo.h"
#include <fstream>
#include <queue>

static void capture_root(const std::shared_ptr<Graph>& input,
                         const std::shared_ptr<GroupManager>& manager,
                         const char* output) {
    auto root = input->copy();
    root->make_switchable();
    pilot::certify(input, manager, root);

    const int vertices = root->get_num_states();
    const int agents = root->get_num_agents();
    std::vector<int> indegree(vertices);
    std::queue<int> ready;
    int64_t fixed_weight_sum = 0;
    for (int v = 0; v < vertices; ++v) {
        indegree[v] = root->get_in_degree(v);
        if (!indegree[v]) ready.push(v);
        for (int w : root->get_out_neighbor_global_ids(v)) {
            const double weight = root->edge_manager->get_edge(v, w).cost;
            if (!search_kernel::small_integer(weight) || weight < 1)
                throw std::runtime_error("unsupported fixed edge weight");
            fixed_weight_sum += int64_t(weight);
        }
    }
    if (fixed_weight_sum + 1 > search_kernel::EXACT_LIMIT)
        throw std::runtime_error("individual path sums outside exact integer range");
    int visited = 0;
    while (!ready.empty()) {
        const int v = ready.front();
        ready.pop();
        ++visited;
        for (int w : root->get_out_neighbor_global_ids(v))
            if (--indegree[w] == 0) ready.push(w);
    }
    if (visited != vertices) throw std::runtime_error("cyclic fixed root");
    if (!root_group_index::built) root_group_index::build(root, manager);

    std::vector<std::pair<int, int>> edges;
    int updated = 0, predecessors = 0, successors = 0;
    auto forward = compute_longest_paths(nullptr, root, edges, false, updated, predecessors, successors);
    auto backward = compute_reverse_longest_paths(nullptr, forward, root, edges, false, updated, predecessors, successors);
    std::vector<int64_t> goal_times(agents);
    int64_t base = 0;
    for (int a = 0; a < agents; ++a) {
        const auto value = forward->at(root->get_global_state_id(a, root->get_num_states(a) - 1));
        if (!search_kernel::small_integer(value)) throw std::runtime_error("invalid goal time");
        base += (goal_times[a] = int64_t(value));
    }

    size_t counted_edges = 0;
    auto groups = nlohmann::json::array();
    for (const auto& group : root_group_index::groups) {
        std::vector<int64_t> plus(agents), minus(agents);
        for (const auto edge : group.edges) {
            ++counted_edges;
            if (root->edge_manager->get_edge(edge.v + 1, edge.u - 1).cost != 1)
                throw std::runtime_error("unsupported reverse edge weight");
            for (int direction = 0; direction < 2; ++direction) {
                const int from = direction ? edge.v + 1 : edge.u;
                const int to = direction ? edge.u - 1 : edge.v;
                auto& profile = direction ? minus : plus;
                const auto prefix = forward->at(from);
                if (!search_kernel::small_integer(prefix)) throw std::runtime_error("invalid prefix");
                for (const auto& item : *backward->at(to)) {
                    const int a = item.first;
                    if (a < 0 || a >= agents || !search_kernel::small_integer(item.second))
                        throw std::runtime_error("invalid suffix");
                    const int64_t increase = int64_t(prefix) + 1 + int64_t(item.second) - goal_times[a];
                    profile[a] = std::max(profile[a], increase);
                }
            }
        }
        const auto zero = [](const auto& values) {
            return std::all_of(values.begin(), values.end(), [](auto value) { return value == 0; });
        };
        if (!zero(plus) && !zero(minus))
            groups.push_back({{"id", group.key}, {"F", plus}, {"B", minus}});
    }
    if (counted_edges != size_t(root->get_num_switchable_edges()))
        throw std::runtime_error("incomplete root group partition");
    std::ofstream stream(output);
    stream << nlohmann::json({{"K", agents}, {"groups", groups}, {"base", base},
                             {"vertices", vertices}, {"switchable_edges", counted_edges},
                             {"online_certified", pilot::certified},
                             {"online_certificate_reason", pilot::certificate_reason}}).dump();
    stream.close();
    if (!stream) throw std::runtime_error("profile write failed");
}

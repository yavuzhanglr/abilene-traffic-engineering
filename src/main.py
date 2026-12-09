"""Reproduce LP-based traffic engineering experiments on the Abilene backbone."""
from __future__ import annotations

import json
import hashlib
import os
import platform
import time
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
import scipy
from scipy.optimize import linprog

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"

NODES = [
    "ATLAM5", "ATLAng", "CHINng", "DNVRng", "HSTNng", "IPLSng",
    "KSCYng", "LOSAng", "NYCMng", "SNVAng", "STTLng", "WASHng",
]


@dataclass
class RoutingResult:
    name: str
    max_utilization: float
    mean_utilization: float
    weighted_path_cost: float
    runtime_s: float
    edge_loads: np.ndarray
    edge_utilizations: np.ndarray
    edges: list[tuple[str, str]]
    solver_status: str = ""


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    demands = pd.read_csv(DATA / "traffic_matrix_20040302_1830.csv")
    topology = pd.read_csv(DATA / "abilene_topology.csv")
    required_demands = {"source", "target", "demand_mbps"}
    required_topology = {"source", "target", "capacity_mbps", "ospf_weight"}
    if not required_demands.issubset(demands.columns):
        raise ValueError(f"Demand file must contain {sorted(required_demands)}")
    if not required_topology.issubset(topology.columns):
        raise ValueError(f"Topology file must contain {sorted(required_topology)}")
    expected_pairs = {(source, target) for source in NODES for target in NODES if source != target}
    actual_pairs = set(zip(demands["source"], demands["target"]))
    if actual_pairs != expected_pairs or demands.duplicated(["source", "target"]).any():
        raise ValueError("Demand input must contain each of the 132 directed non-self OD pairs exactly once.")
    arc_pairs = set(zip(topology["source"], topology["target"]))
    if len(arc_pairs) != len(topology) or any((v, u) not in arc_pairs for u, v in arc_pairs):
        raise ValueError("Topology must contain unique directed arcs with a reverse arc for every link.")
    if not set(topology["source"]).union(topology["target"]).issubset(set(NODES)):
        raise ValueError("Topology contains a node outside the defined Abilene node set.")
    if (demands["demand_mbps"] < 0).any() or (topology["capacity_mbps"] <= 0).any():
        raise ValueError("Demands must be nonnegative and capacities must be positive.")
    if (topology["ospf_weight"] <= 0).any():
        raise ValueError("OSPF weights must be positive.")
    return demands, topology


def build_graph(topology: pd.DataFrame) -> nx.DiGraph:
    graph = nx.DiGraph()
    graph.add_nodes_from(NODES)
    for row in topology.itertuples(index=False):
        graph.add_edge(
            row.source,
            row.target,
            capacity=float(row.capacity_mbps),
            weight=float(row.ospf_weight),
        )
    return graph


def ecmp_baseline(
    graph: nx.DiGraph, demands: pd.DataFrame, name: str = "OSPF-ECMP"
) -> RoutingResult:
    """Per-node equal splitting among all shortest-cost next hops.

    For each destination, the shortest-path DAG is computed. At every node,
    flow is split equally among outgoing arcs that preserve shortest-path cost.
    This is a flow-level ECMP abstraction, not packet/hash-level emulation.
    """
    start = time.perf_counter()
    edges = list(graph.edges())
    edge_index = {edge: i for i, edge in enumerate(edges)}
    loads = np.zeros(len(edges), dtype=float)
    weighted_cost = 0.0

    reverse_graph = graph.reverse(copy=True)
    for row in demands.itertuples(index=False):
        # Distance from every node to this commodity's destination.
        distances = nx.single_source_dijkstra_path_length(
            reverse_graph, row.target, weight="weight"
        )
        if row.source not in distances:
            raise RuntimeError(f"No route exists for {row.source}->{row.target}.")

        # Positive link weights make the shortest-path next-hop graph acyclic.
        node_flow = {node: 0.0 for node in graph.nodes}
        node_flow[row.source] = float(row.demand_mbps)
        ordered_nodes = sorted(
            (node for node in graph.nodes if node in distances),
            key=lambda node: distances[node], reverse=True
        )
        for node in ordered_nodes:
            amount = node_flow[node]
            if amount <= 0.0 or node == row.target:
                continue
            successors = [
                nxt for nxt in graph.successors(node)
                if nxt in distances
                and abs(graph[node][nxt]["weight"] + distances[nxt] - distances[node]) <= 1e-8
            ]
            if not successors:
                raise RuntimeError(f"No shortest-path next hop from {node} to {row.target}.")
            share = amount / len(successors)
            for nxt in successors:
                loads[edge_index[(node, nxt)]] += share
                node_flow[nxt] += share
        weighted_cost += float(row.demand_mbps) * float(distances[row.source])

    capacities = np.array([graph[u][v]["capacity"] for u, v in edges])
    utilization = loads / capacities
    return RoutingResult(
        name=name,
        max_utilization=float(utilization.max()),
        mean_utilization=float(utilization.mean()),
        weighted_path_cost=float(weighted_cost),
        runtime_s=time.perf_counter() - start,
        edge_loads=loads,
        edge_utilizations=utilization,
        edges=edges,
        solver_status="Equal splitting at each router across all minimum-OSPF-cost next hops",
    )


def solve_minimax_lp(
    graph: nx.DiGraph, demands: pd.DataFrame, name: str = "LP"
) -> RoutingResult:
    """Solve a two-stage lexicographic LP: min max-utilization, then route cost."""
    start = time.perf_counter()
    edges = list(graph.edges())
    capacities = np.array([graph[u][v]["capacity"] for u, v in edges], dtype=float)
    weights = np.array([graph[u][v]["weight"] for u, v in edges], dtype=float)
    demand_rows = list(demands.itertuples(index=False))
    k_count, e_count = len(demand_rows), len(edges)
    flow_var_count = k_count * e_count
    utilization_idx = flow_var_count
    variable_count = flow_var_count + 1

    # One flow-balance equality per OD pair and node, omitting the destination
    # equation because it is linearly dependent on the remaining node equations.
    a_eq = np.zeros((k_count * (len(NODES) - 1), variable_count), dtype=float)
    b_eq = np.zeros(k_count * (len(NODES) - 1), dtype=float)
    row_idx = 0
    for k, demand in enumerate(demand_rows):
        for node in NODES:
            if node == demand.target:
                continue
            for e, (u, v) in enumerate(edges):
                x_idx = k * e_count + e
                if u == node:
                    a_eq[row_idx, x_idx] += 1.0
                if v == node:
                    a_eq[row_idx, x_idx] -= 1.0
            b_eq[row_idx] = float(demand.demand_mbps) if node == demand.source else 0.0
            row_idx += 1

    # sum_k f[k,e] - U * capacity[e] <= 0 for each directed link.
    a_ub = np.zeros((e_count, variable_count), dtype=float)
    b_ub = np.zeros(e_count, dtype=float)
    for e in range(e_count):
        a_ub[e, e::e_count] = 1.0
        a_ub[e, utilization_idx] = -capacities[e]

    # Stage 1: minimize the maximum utilization U.
    c_stage1 = np.zeros(variable_count, dtype=float)
    c_stage1[utilization_idx] = 1.0
    bounds_stage1 = [(0.0, None)] * flow_var_count + [(0.0, None)]
    stage1 = linprog(
        c_stage1,
        A_ub=a_ub,
        b_ub=b_ub,
        A_eq=a_eq,
        b_eq=b_eq,
        bounds=bounds_stage1,
        method="highs",
    )
    if not stage1.success:
        raise RuntimeError(f"Stage-1 LP failed: {stage1.message}")
    optimal_u = float(stage1.x[utilization_idx])

    # Stage 2: among minimax-optimal routings, minimize total OSPF-weighted
    # traffic cost. This discourages unnecessarily long detours.
    a_ub_stage2 = np.zeros((e_count, flow_var_count), dtype=float)
    for e in range(e_count):
        a_ub_stage2[e, e::e_count] = 1.0
    b_ub_stage2 = capacities * (optimal_u + 1e-9)
    c_stage2 = np.tile(weights, k_count)
    stage2 = linprog(
        c_stage2,
        A_ub=a_ub_stage2,
        b_ub=b_ub_stage2,
        A_eq=a_eq[:, :flow_var_count],
        b_eq=b_eq,
        bounds=[(0.0, None)] * flow_var_count,
        method="highs",
    )
    if not stage2.success:
        raise RuntimeError(f"Stage-2 LP failed: {stage2.message}")

    flow = stage2.x.reshape(k_count, e_count)
    loads = flow.sum(axis=0)
    utilization = loads / capacities

    # Independent post-solve audit using every node equation (including the
    # destination equation omitted from the solver's linearly dependent rows).
    max_balance_residual = 0.0
    for k, demand in enumerate(demand_rows):
        balance = np.zeros(len(NODES), dtype=float)
        node_index = {node: i for i, node in enumerate(NODES)}
        for e, (u, v) in enumerate(edges):
            balance[node_index[u]] += flow[k, e]
            balance[node_index[v]] -= flow[k, e]
        rhs = np.zeros(len(NODES), dtype=float)
        rhs[node_index[demand.source]] = float(demand.demand_mbps)
        rhs[node_index[demand.target]] = -float(demand.demand_mbps)
        max_balance_residual = max(max_balance_residual, float(np.max(np.abs(balance - rhs))))
    max_capacity_excess = float(np.max(loads - capacities * (optimal_u + 1e-7)))
    if max_balance_residual > 1e-6 or max_capacity_excess > 1e-5 or np.min(flow) < -1e-8:
        raise RuntimeError(
            "LP solution failed post-solve validation: "
            f"balance residual={max_balance_residual:g}, "
            f"capacity excess={max_capacity_excess:g}, min flow={np.min(flow):g}"
        )

    return RoutingResult(
        name=name,
        max_utilization=float(utilization.max()),
        mean_utilization=float(utilization.mean()),
        weighted_path_cost=float(c_stage2 @ stage2.x),
        runtime_s=time.perf_counter() - start,
        edge_loads=loads,
        edge_utilizations=utilization,
        edges=edges,
        solver_status=f"HiGHS optimal; stage-1 U*={optimal_u:.10f}; stage 2 cost-minimized",
    )


def solve_case(
    topology: pd.DataFrame, demands: pd.DataFrame, scenario: str
) -> tuple[RoutingResult, RoutingResult]:
    graph = build_graph(topology)
    return (
        ecmp_baseline(graph, demands, name=f"ECMP - {scenario}"),
        solve_minimax_lp(graph, demands, name=f"LP - {scenario}"),
    )


def percent_improvement(baseline: float, optimized: float) -> float:
    return 100.0 * (baseline - optimized) / baseline if baseline else 0.0


def run_traffic_scaling_experiment(
    topology: pd.DataFrame,
    demands: pd.DataFrame,
    multipliers: tuple[int, ...] = (1, 2, 5, 10, 12),
) -> pd.DataFrame:
    """Evaluate ECMP and minimax routing at each uniform demand multiplier."""
    rows: list[dict[str, float | int]] = []
    for multiplier in multipliers:
        scaled = demands.copy()
        scaled["demand_mbps"] = scaled["demand_mbps"] * multiplier
        ecmp, lp = solve_case(topology, scaled, f"{multiplier}x")
        rows.append({
            "scale": multiplier,
            "ecmp_max_util_pct": 100.0 * ecmp.max_utilization,
            "lp_max_util_pct": 100.0 * lp.max_utilization,
            "relative_reduction_pct": percent_improvement(
                ecmp.max_utilization, lp.max_utilization
            ),
        })
    return pd.DataFrame(rows)


def run_single_link_failure_experiment(
    topology: pd.DataFrame, demands: pd.DataFrame
) -> pd.DataFrame:
    """Remove both directions of each physical link and reroute all OD demands."""
    link_pairs = sorted({
        tuple(sorted((row.source, row.target)))
        for row in topology.itertuples(index=False)
    })
    rows: list[dict[str, object]] = []

    for u, v in link_pairs:
        failed = topology[~(
            ((topology.source == u) & (topology.target == v))
            | ((topology.source == v) & (topology.target == u))
        )].copy()
        failed_graph = build_graph(failed)
        if not nx.is_strongly_connected(failed_graph):
            rows.append({
                "failed_physical_link": f"{u}--{v}",
                "status": "infeasible: bridge disconnects network",
                "ecmp_max_util_pct": np.nan,
                "lp_max_util_pct": np.nan,
                "relative_reduction_pct": np.nan,
                "ecmp_cost": np.nan,
                "lp_cost": np.nan,
            })
            continue

        ecmp, lp = solve_case(failed, demands, f"failure_{u}_{v}")
        rows.append({
            "failed_physical_link": f"{u}--{v}",
            "status": "feasible",
            "ecmp_max_util_pct": 100.0 * ecmp.max_utilization,
            "lp_max_util_pct": 100.0 * lp.max_utilization,
            "relative_reduction_pct": percent_improvement(
                ecmp.max_utilization, lp.max_utilization
            ),
            "ecmp_cost": ecmp.weighted_path_cost,
            "lp_cost": lp.weighted_path_cost,
        })
    return pd.DataFrame(rows)


def summarize_single_link_failures(failures: pd.DataFrame) -> dict[str, object]:
    """Compute the aggregate N-1 statistics reported by the paper."""
    feasible = failures.loc[failures["status"] == "feasible"].copy()
    if feasible.empty:
        raise RuntimeError("No feasible single-link failure scenarios were found.")

    improved = feasible[feasible["relative_reduction_pct"] > 1e-7]
    tied = feasible[feasible["relative_reduction_pct"].abs() <= 1e-7]
    worst = feasible.loc[feasible["ecmp_max_util_pct"].idxmax()]
    return {
        "feasible_single_link_failures": int(len(feasible)),
        "infeasible_bridge_failures": int((failures["status"] != "feasible").sum()),
        "mean_ecmp_max_util_pct": float(feasible["ecmp_max_util_pct"].mean()),
        "mean_lp_max_util_pct": float(feasible["lp_max_util_pct"].mean()),
        "mean_relative_reduction_pct": float(feasible["relative_reduction_pct"].mean()),
        "median_relative_reduction_pct": float(feasible["relative_reduction_pct"].median()),
        "highest_ecmp_max_util_across_scenarios_pct": float(feasible["ecmp_max_util_pct"].max()),
        "highest_lp_max_util_across_scenarios_pct": float(feasible["lp_max_util_pct"].max()),
        "worst_ecmp_failed_link": str(worst["failed_physical_link"]),
        "lp_max_util_at_worst_ecmp_scenario_pct": float(worst["lp_max_util_pct"]),
        "failures_lp_improved": int(len(improved)),
        "failures_tied": int(len(tied)),
    }


def make_figures(
    topology: pd.DataFrame,
    normal_ecmp: RoutingResult,
    normal_lp: RoutingResult,
    stress_df: pd.DataFrame,
    failures_df: pd.DataFrame,
) -> None:
    """Generate every figure used to present the numerical experiments."""
    FIGURES.mkdir(exist_ok=True)
    graph = build_graph(topology)
    undirected = nx.Graph(graph)
    pos = nx.spring_layout(undirected, seed=17, k=1.4)

    # Figure 1: Abilene topology.
    fig, ax = plt.subplots(figsize=(9, 6))
    nx.draw_networkx_edges(undirected, pos, ax=ax, width=1.8, edge_color="#7c8798")
    nx.draw_networkx_nodes(
        undirected, pos, ax=ax, node_size=920, node_color="#dbeafe",
        edgecolors="#1d4ed8", linewidths=1.5,
    )
    nx.draw_networkx_labels(undirected, pos, ax=ax, font_size=8, font_weight="bold")
    ax.set_title("Abilene backbone topology (15 bidirectional links)", fontsize=13, weight="bold")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(FIGURES / "abilene_topology.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Figure 2: Per-directed-link normal-operation utilization.
    order = np.argsort(normal_ecmp.edge_utilizations)[::-1]
    labels = [f"{normal_ecmp.edges[i][0]}→{normal_ecmp.edges[i][1]}" for i in order]
    x = np.arange(len(order))
    fig, ax = plt.subplots(figsize=(11, 5.2))
    ax.plot(x, normal_ecmp.edge_utilizations[order] * 100, marker="o", linewidth=1.8, label="OSPF ECMP")
    ax.plot(x, normal_lp.edge_utilizations[order] * 100, marker="s", linewidth=1.8, label="Minimax LP")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=65, ha="right", fontsize=7)
    ax.set_ylabel("Link utilization (%)")
    ax.set_xlabel("Directed link (sorted by ECMP utilization)")
    ax.set_title("Per-link utilization: ECMP vs. LP routing")
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "link_utilization_comparison.png", dpi=220)
    plt.close(fig)

    # Figure 3: Uniform traffic-growth stress test.
    fig, ax = plt.subplots(figsize=(7.6, 5))
    ax.plot(stress_df["scale"], stress_df["ecmp_max_util_pct"], marker="o", linewidth=2, label="OSPF ECMP")
    ax.plot(stress_df["scale"], stress_df["lp_max_util_pct"], marker="s", linewidth=2, label="Minimax LP")
    ax.axhline(100, linestyle="--", linewidth=1.2, color="#b91c1c", label="Capacity limit")
    ax.set_xlabel("Uniform demand multiplier")
    ax.set_ylabel("Maximum link utilization (%)")
    ax.set_title("Traffic-growth stress test")
    ax.set_xticks(stress_df["scale"])
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "traffic_scaling_stress.png", dpi=220)
    plt.close(fig)

    # Figure 4: Maximum utilization under each feasible N-1 scenario.
    feasible = failures_df.loc[failures_df["status"] == "feasible"].copy()
    plot_df = feasible.sort_values("ecmp_max_util_pct", ascending=False)
    x = np.arange(len(plot_df))
    fig, ax = plt.subplots(figsize=(10.5, 5.4))
    ax.plot(x, plot_df["ecmp_max_util_pct"], marker="o", label="OSPF-ECMP")
    ax.plot(x, plot_df["lp_max_util_pct"], marker="s", label="Minimax LP")
    ax.set_xticks(x)
    ax.set_xticklabels(plot_df["failed_physical_link"], rotation=55, ha="right", fontsize=8)
    ax.set_ylabel("Maximum directed-link utilization (%)")
    ax.set_xlabel("Failed physical link (both directions removed)")
    ax.set_title("N-1 physical-link failure analysis")
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "n1_failure_analysis.png", dpi=220)
    plt.close(fig)


def main() -> None:
    """Run the complete paper experiment and regenerate all reported outputs."""
    RESULTS.mkdir(exist_ok=True)
    FIGURES.mkdir(exist_ok=True)
    demands, topology = load_inputs()
    graph = build_graph(topology)

    # 1. Normal-operation baseline and minimax LP.
    normal_ecmp, normal_lp = solve_case(topology, demands, "normal")

    # 2. Uniform traffic scaling scenarios.
    stress_df = run_traffic_scaling_experiment(topology, demands)
    stress_df.to_csv(RESULTS / "traffic_scaling.csv", index=False)

    # 3. N-1 physical-link failure scenarios.
    failure_df = run_single_link_failure_experiment(topology, demands)
    failure_df.to_csv(RESULTS / "n1_link_failures.csv", index=False)
    fstats = summarize_single_link_failures(failure_df)

    # 4. Per-directed-link baseline and optimized loads/utilizations.
    normal_links = pd.DataFrame({
        "source": [u for u, _ in normal_ecmp.edges],
        "target": [v for _, v in normal_ecmp.edges],
        "capacity_mbps": [graph[u][v]["capacity"] for u, v in normal_ecmp.edges],
        "ecmp_load_mbps": normal_ecmp.edge_loads,
        "ecmp_utilization_pct": normal_ecmp.edge_utilizations * 100,
        "lp_load_mbps": normal_lp.edge_loads,
        "lp_utilization_pct": normal_lp.edge_utilizations * 100,
    })
    normal_links.to_csv(RESULTS / "link_utilization.csv", index=False)

    # 5. Compact normal-operation summary.
    summary = pd.DataFrame([
        {
            "scenario": "Normal", "routing": normal_ecmp.name,
            "max_utilization_pct": 100 * normal_ecmp.max_utilization,
            "mean_utilization_pct": 100 * normal_ecmp.mean_utilization,
            "weighted_path_cost": normal_ecmp.weighted_path_cost,
            "runtime_s": normal_ecmp.runtime_s,
        },
        {
            "scenario": "Normal", "routing": normal_lp.name,
            "max_utilization_pct": 100 * normal_lp.max_utilization,
            "mean_utilization_pct": 100 * normal_lp.mean_utilization,
            "weighted_path_cost": normal_lp.weighted_path_cost,
            "runtime_s": normal_lp.runtime_s,
        },
    ])
    summary.to_csv(RESULTS / "summary.csv", index=False)

    # 6. Runtime/environment and provenance metadata.
    cpu_model = platform.processor() or "Unknown"
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8") as cpu_file:
            for line in cpu_file:
                if line.lower().startswith("model name"):
                    cpu_model = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass

    memory_gib = None
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as mem_file:
            for line in mem_file:
                if line.startswith("MemTotal:"):
                    memory_gib = round(int(line.split()[1]) / (1024 ** 2), 2)
                    break
    except (OSError, ValueError):
        pass

    metadata = {
        "dataset_name": "Abilene dynamic traffic matrix snapshot",
        "dataset_timestamp": "2004-03-02 18:30 (timezone not specified in source)",
        "dataset_granularity": "5 minutes",
        "dataset_scope_used": "one measured OD matrix; not the full 48,096-matrix archive",
        "number_of_nodes": len(NODES),
        "number_of_bidirectional_links": len(topology) // 2,
        "number_of_directed_arcs": len(topology),
        "number_of_od_demands": len(demands),
        "number_of_flow_variables": int(len(demands) * len(topology)),
        "number_of_decision_variables_including_utilization": int(len(demands) * len(topology) + 1),
        "number_of_reduced_flow_balance_equalities": int(len(demands) * (len(NODES) - 1)),
        "number_of_directed_link_capacity_constraints": int(len(topology)),
        "second_stage_utilization_tolerance": 1e-9,
        "directed_link_capacity_values_mbps": {
            str(float(capacity)): int(count)
            for capacity, count in topology["capacity_mbps"].value_counts().sort_index().items()
        },
        "total_demand_mbps": float(demands.demand_mbps.sum()),
        "baseline_max_utilization_pct": 100 * normal_ecmp.max_utilization,
        "lp_max_utilization_pct": 100 * normal_lp.max_utilization,
        "max_utilization_reduction_pct": percent_improvement(
            normal_ecmp.max_utilization, normal_lp.max_utilization
        ),
        "weighted_path_cost_increase_pct": 100 * (
            normal_lp.weighted_path_cost / normal_ecmp.weighted_path_cost - 1
        ),
        "n1_failure_statistics": fstats,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu_model": cpu_model,
        "logical_cpu_count": os.cpu_count(),
        "memory_gib_approx": memory_gib,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "networkx": nx.__version__,
        "pandas": pd.__version__,
        "solver": "SciPy linprog / HiGHS",
        "traffic_input_sha256": hashlib.sha256(
            (DATA / "traffic_matrix_20040302_1830.csv").read_bytes()
        ).hexdigest(),
        "topology_input_sha256": hashlib.sha256(
            (DATA / "abilene_topology.csv").read_bytes()
        ).hexdigest(),
        "traffic_matrix_source_url": "https://raw.githubusercontent.com/qarawlus/coordination-simulation/master/params/convert_traces/directed-abilene-zhang-5min-over-6months-ALL/demandMatrix-abilene-zhang-5min-20040302-1830.xml",
        "official_dynamic_collection_url": "https://sndlib.put.poznan.pl/dynamicmatrices.overview.action",
        "topology_source_url": "https://raw.githubusercontent.com/fnss/fnss/master/test/resources/abilene-topo.txt",
    }
    (RESULTS / "run_metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )

    # 7. Generate all figures used to visualize the paper experiments.
    make_figures(topology, normal_ecmp, normal_lp, stress_df, failure_df)

    print("\n=== Normal operation ===")
    print(summary.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\n=== Demand scaling ===")
    print(stress_df.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\n=== N-1 physical-link failure summary ===")
    print(json.dumps(fstats, indent=2))
    print("\n=== Per-link N-1 results ===")
    print(failure_df.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\nGenerated outputs:")
    for output in sorted(RESULTS.glob("*")):
        if output.is_file():
            print(f"  {output.relative_to(ROOT)}")
    for output in sorted(FIGURES.glob("*.png")):
        print(f"  {output.relative_to(ROOT)}")


if __name__ == "__main__":
    from contextlib import redirect_stdout
    from io import StringIO
    import traceback

    RESULTS.mkdir(exist_ok=True)
    captured = StringIO()
    try:
        with redirect_stdout(captured):
            main()
    except Exception:
        output = captured.getvalue() + traceback.format_exc()
        (RESULTS / "console_output.txt").write_text(output, encoding="utf-8")
        print(output, end="")
        raise SystemExit(1)
    else:
        output = captured.getvalue()
        (RESULTS / "console_output.txt").write_text(output, encoding="utf-8")
        print(output, end="")

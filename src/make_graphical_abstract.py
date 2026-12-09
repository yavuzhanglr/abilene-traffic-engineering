"""Create the data-driven graphical abstract from reproducible experiment outputs."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
OUT = ROOT / "graphical_abstract.png"

nodes = [
    "ATLAM5", "ATLAng", "CHINng", "DNVRng", "HSTNng", "IPLSng",
    "KSCYng", "LOSAng", "NYCMng", "SNVAng", "STTLng", "WASHng",
]
topo = pd.read_csv(DATA / "abilene_topology.csv")
loads = pd.read_csv(RESULTS / "link_utilization.csv")
summary = pd.read_csv(RESULTS / "summary.csv")
failure = pd.read_csv(RESULTS / "n1_link_failures.csv")
metadata = pd.read_json(RESULTS / "run_metadata.json", typ="series")

# One undirected display edge uses the larger directional utilization.
util_col_ecmp = {(r.source, r.target): r.ecmp_utilization_pct for r in loads.itertuples()}
util_col_lp = {(r.source, r.target): r.lp_utilization_pct for r in loads.itertuples()}
phys = sorted({tuple(sorted((r.source, r.target))) for r in topo.itertuples()})
G = nx.Graph()
G.add_nodes_from(nodes)
G.add_edges_from(phys)
pos = nx.spring_layout(G, seed=15, k=1.15)

normal_ecmp = summary.iloc[0]
normal_lp = summary.iloc[1]
red = float(metadata["max_utilization_reduction_pct"])
cost = float(metadata["weighted_path_cost_increase_pct"])
fstats = metadata["n1_failure_statistics"]
failure_red = float(fstats["mean_relative_reduction_pct"])

fig = plt.figure(figsize=(16, 9), facecolor="#f7f9fc")
fig.text(0.5, 0.955, "OPTIMIZATION-BASED TRAFFIC ENGINEERING", ha="center",
         va="center", fontsize=22, fontweight="bold", color="#14213d")
fig.text(0.5, 0.915, "Abilene backbone | Minimize maximum directed-link utilization with a multi-commodity-flow LP",
         ha="center", va="center", fontsize=11.5, color="#46556b")

# Two consistent topology panels.
for x0, title, util_map, cmap_title in [
    (0.045, "OSPF-weight ECMP baseline", util_col_ecmp, "ECMP"),
    (0.555, "Minimax LP traffic engineering", util_col_lp, "LP"),
]:
    ax = fig.add_axes([x0, 0.37, 0.39, 0.45])
    vals = [max(util_map[(u, v)], util_map[(v, u)]) for u, v in phys]
    widths = [1.0 + 2.6 * (v / max(vals)) for v in vals]
    nx.draw_networkx_edges(G, pos, ax=ax, width=widths, edge_color=vals,
                           edge_cmap=plt.cm.YlOrRd, edge_vmin=0, edge_vmax=max(vals),
                           alpha=0.95)
    nx.draw_networkx_nodes(G, pos, ax=ax, node_size=730, node_color="#dce8f4",
                           edgecolors="#315477", linewidths=1.3)
    nx.draw_networkx_labels(G, pos, ax=ax, font_size=7.5, font_weight="bold", font_color="#14213d")
    ax.set_title(title, fontsize=14, fontweight="bold", color="#14213d", pad=12)
    ax.axis("off")

# Optimization arrow between the two network panels.
fig.text(0.5, 0.59, "→", ha="center", va="center", fontsize=42, color="#21618c", fontweight="bold")
fig.text(0.5, 0.525, "LP solver\nHiGHS", ha="center", va="center", fontsize=10, color="#21618c", fontweight="bold")

# Metrics band.
metric_y = 0.20
cards = [
    (0.055, 0.27, "PEAK LINK UTILIZATION", f"{normal_ecmp.max_utilization_pct:.2f}%  →  {normal_lp.max_utilization_pct:.2f}%",
     f"{red:.2f}% lower under LP", "#176b87"),
    (0.365, 0.27, "N-1 FAILURE ROBUSTNESS", f"{failure_red:.2f}% mean reduction",
     "Across 14 feasible single-link outages", "#2b7a4b"),
    (0.675, 0.27, "ROUTING-COST TRADE-OFF", f"+{cost:.2f}% weighted cost",
     "OSPF metric × Mbps; not measured latency", "#9a5b13"),
]
for x, w, label, value, desc, color in cards:
    ax = fig.add_axes([x, metric_y, w, 0.14])
    ax.set_facecolor("white")
    for spine in ax.spines.values():
        spine.set_edgecolor("#d8e0ea")
        spine.set_linewidth(1.1)
    ax.set_xticks([]); ax.set_yticks([])
    ax.text(0.04, 0.78, label, transform=ax.transAxes, fontsize=8.5, fontweight="bold", color=color)
    ax.text(0.04, 0.43, value, transform=ax.transAxes, fontsize=15, fontweight="bold", color="#14213d")
    ax.text(0.04, 0.14, desc, transform=ax.transAxes, fontsize=7.7, color="#566579")

fig.text(0.5, 0.095,
         "Measured input: one 5-minute Abilene OD matrix (2004-03-02 18:30; 132 directed demands). "
         "N-1: 14 feasible physical-link failures; one bridge outage disconnects the network.",
         ha="center", va="center", fontsize=9, color="#46556b")
fig.text(0.5, 0.058,
         "Idealized fractional routing model; historical benchmark data; scenario results do not imply packet-level or present-day network performance.",
         ha="center", va="center", fontsize=8, color="#68778b")

fig.savefig(OUT, dpi=220, bbox_inches="tight", facecolor=fig.get_facecolor())
print(f"Saved {OUT}")

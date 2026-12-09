# Minimax Traffic Engineering in the Abilene Backbone Network

A reproducible optimization project comparing OSPF-weighted Equal-Cost Multi-Path (ECMP) routing with a minimax multi-commodity flow linear programming (LP) model on the Abilene backbone network.

The repository contains the implementation, input data, validation tests, numerical outputs, and figures. The paper PDF and graphical abstract are separate submission files and are intentionally not included.

## Repository Structure

```text
abilene-traffic-engineering/
├── MANIFEST_SHA256.txt
├── README.md
├── requirements.txt
├── data/
│   ├── traffic_matrix_20040302_1830.csv
│   ├── abilene_topology.csv
│   └── README.md
├── src/
│   └── main.py
├── tests/
│   └── test_model.py
├── results/
│   ├── summary.csv
│   ├── link_utilization.csv
│   ├── traffic_scaling.csv
│   ├── n1_link_failures.csv
│   ├── run_metadata.json
│   └── console_output.txt
└── figures/
    ├── abilene_topology.png
    ├── link_utilization_comparison.png
    ├── traffic_scaling_stress.png
    └── n1_failure_analysis.png
```

## Methodology

The optimization model is a continuous multi-commodity flow LP. Its objective is to minimize maximum utilization across all directed links. A second optimization stage selects a minimum OSPF-weighted-cost solution among solutions that preserve the optimal maximum utilization (within a small numerical tolerance).

The LP enforces per-commodity flow conservation, directed-link capacity constraints, and nonnegative flow variables. It is solved using SciPy's `linprog` interface with the HiGHS solver.

The ECMP baseline is a flow-level abstraction: at each router, traffic is equally split among outgoing next hops that preserve minimum OSPF path cost. It is not a packet-level or hash-based router simulation.

### Experiments

1. **Normal-operation comparison:** OSPF-weighted ECMP versus the minimax LP.
2. **Traffic scaling:** Uniform demand multipliers of 1x, 2x, 5x, 10x, and 12x.
3. **Single-link failure analysis:** Each of the 15 bidirectional physical links is removed in both directions. The resulting topology is checked for connectivity before the routing models are solved.

## Dataset

The included inputs describe the Abilene network with 12 routers, 15 bidirectional physical links (30 directed arcs), and 132 directed origin-destination demands.

The traffic input is one measured five-minute matrix dated March 2, 2004, at 18:30. The topology includes published OSPF weights and capacities. See [`data/README.md`](data/README.md) for provenance, units, transformations, source URLs, and SHA-256 checksums.

**Scope:** The empirical analysis uses one measured traffic-matrix snapshot, not the entire 48,096-matrix archive. Traffic scaling values are synthetic stress scenarios, not additional measurements.

## Requirements

- Python 3.10 or newer.
- Dependencies listed in `requirements.txt`.

## Installation

Clone the repository:

```bash
git clone https://github.com/yavuzhanglr/abilene-traffic-engineering.git
cd abilene-traffic-engineering
```

Create and activate a virtual environment:

```bash
python -m venv .venv
```

**Windows PowerShell:**

```powershell
.venv\Scripts\Activate.ps1
```

**macOS/Linux:**

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Reproducing the Paper's Results and Figures

There is one entry point. From the repository root, run:

```bash
python src/main.py
```

This command reruns the complete experiment from the two included input CSV files. It computes the ECMP baseline and minimax LP, evaluates all traffic-scaling cases and all 15 physical-link failures, performs post-solve feasibility checks, and regenerates the numerical outputs and figures.

The run regenerates:

- `results/summary.csv` — normal-operation metrics for ECMP and LP.
- `results/link_utilization.csv` — load and utilization for every directed link.
- `results/traffic_scaling.csv` — ECMP and LP maximum utilization at each demand multiplier.
- `results/n1_link_failures.csv` — results for every physical-link failure, including the infeasible bridge outage.
- `results/run_metadata.json` — dataset provenance, software environment, solver, model dimensions, and aggregate metrics.
- All four PNG figures in `figures/`, including the topology, link-utilization comparison, traffic-scaling plot, and N-1 failure analysis.
- `results/console_output.txt` — complete execution log, including the numerical tables printed by the program.

The generated CSV files and console output contain the numerical values to compare against the paper. The figures provide the corresponding visual comparisons. No separate reproduction script, LaTeX table generator, graphical-abstract generator, or LaTeX installation is required.

## Tests

Run the automated tests:

```bash
python -m unittest discover -s tests -v
```

The tests check dataset coverage, normal-operation results, traffic-scaling results, and single-link-failure outcomes.

## Interpretation and Limitations

- The LP permits continuous fractional splitting of each OD demand across routes. A practical deployment may require tunnels, SDN, or segment routing.
- The ECMP baseline equally splits flow at each router among minimum-OSPF-cost next hops. It does not emulate packet hashing.
- OSPF-weighted traffic cost is measured in Mbps multiplied by OSPF metric. It is not latency, physical distance, or monetary cost.
- Only one measured historical traffic matrix is used for the empirical baseline.
- Uniform demand scaling is a synthetic capacity stress test. Because the model is linear and homogeneous, proportional scaling is not independent empirical evidence.
- Single-link failure scenarios assume traffic can be reoptimized after the failure.
- Packet-level hashing, queueing delay, packet loss, and routing convergence are not modeled.
- Removing one bridge disconnects the topology, making all-OD routing infeasible for that scenario.

## Data Sources

- SNDlib: [Abilene Dynamic Traffic Matrices](https://sndlib.put.poznan.pl/dynamicmatrices.overview.action)
- FNSS: [Abilene Network Topology](https://github.com/fnss/fnss/blob/master/test/resources/abilene-topo.txt)
- Zhang et al. (2003): [Fast Accurate Computation of Large-Scale IP Traffic Matrices from Link Loads](https://doi.org/10.1145/885651.781053)

## License

Provided for academic and research purposes. Consult the original data sources for their reuse terms and preserve attribution.

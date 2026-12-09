# Minimax Traffic Engineering in the Abilene Backbone Network

A reproducible optimization project comparing OSPF-weighted Equal-Cost Multi-Path (ECMP) routing with a minimax multi-commodity flow linear programming (LP) model on the Abilene backbone network.

The project investigates how centralized traffic engineering can reduce maximum network link utilization under normal operating conditions, increased traffic demand, and single-link failures.

## Project Structure

```text
abilene-traffic-engineering/
├── README.md
├── requirements.txt
├── data/
│   ├── traffic_matrix_20040302_1830.csv
│   ├── abilene_topology.csv
│   └── README.md
├── src/
│   ├── main.py
│   ├── generate_paper_tables.py
│   └── reproduce.py
├── tests/
│   └── test_model.py
├── results/
│   ├── summary.csv
│   ├── link_utilization.csv
│   ├── traffic_scaling.csv
│   ├── n1_link_failures.csv
│   ├── run_metadata.json
│   ├── console_output.txt
│   └── generated LaTeX tables and macros
└── figures/
    ├── abilene_topology.png
    ├── link_utilization_comparison.png
    ├── traffic_scaling_stress.png
    └── n1_failure_analysis.png
```

The `results/` and `figures/` directories contain generated experimental outputs. They are included for reference and can be regenerated using the reproduction workflow.

## Methodology

The project formulates traffic engineering as a continuous multi-commodity flow linear programming problem.

The primary objective is to minimize maximum utilization across all directed network links while satisfying:

- Flow conservation constraints.
- Link capacity constraints.
- Non-negativity constraints on traffic flows.

A two-stage lexicographic optimization approach is used:

1. Minimize the maximum link utilization.
2. Minimize total OSPF-weighted traffic cost while maintaining the optimal maximum utilization.

The implementation uses SciPy's `linprog` interface with the HiGHS solver.

### Experimental Evaluations

Three main experiments are performed:

1. **Baseline comparison:** Compares OSPF-weighted ECMP routing against the minimax LP solution under normal network conditions.
2. **Traffic scaling:** Evaluates network utilization under uniform demand multipliers of 1x, 2x, 5x, 10x, and 12x.
3. **Single-link failure analysis:** Evaluates routing performance after removing each of the 15 bidirectional physical links, including both directions.

The implementation also performs automated checks of flow conservation, non-negativity, and capacity feasibility.

## Dataset

The experiments use the following inputs:

- Abilene backbone topology: 12 routers and 15 bidirectional physical links (30 directed arcs).
- A measured five-minute origin-destination traffic matrix dated March 2, 2004, at 18:30.
- Published OSPF link weights and link capacities.

Both input datasets are included in the `data/` directory.

See `data/README.md` for source URLs, provenance, units, transformations, and SHA-256 checksums.

**Data scope:** The empirical evaluation uses one historical measured traffic-matrix snapshot, not the complete 48,096-matrix archive. Traffic scaling and single-link failure experiments are controlled scenarios, not additional measured traffic observations.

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

## Reproducing the Experiments

Run the complete workflow from the repository root:

```bash
python src/reproduce.py
```

The workflow:

1. Loads and validates the input datasets.
2. Computes the OSPF-weighted ECMP baseline.
3. Solves the two-stage minimax multi-commodity flow LP.
4. Evaluates traffic scaling scenarios and single-link failures.
5. Generates numerical result CSV files and experiment metadata.
6. Generates supporting LaTeX tables and result macros.
7. Generates experiment figures.

Generated outputs are saved in the `results/` and `figures/` directories.

The complete execution log is saved as:

```text
results/console_output.txt
```

## Running the Tests

Run the automated test suite:

```bash
python -m unittest discover -s tests -v
```

The tests validate the input datasets, optimization results, and single-link failure classification.

## Model Interpretation

The LP is a continuous multi-commodity flow model that allows fractional splitting of each origin-destination demand across multiple routes.

The baseline is a flow-level abstraction that equally splits traffic among minimum-OSPF-cost next hops. It is not a packet-level simulation of router ECMP.

The optimized solution represents a centralized traffic-engineering benchmark. Implementing such fractional routing may require mechanisms such as tunnels, SDN, or segment routing.

The reported OSPF-weighted traffic cost is measured in Mbps multiplied by OSPF metric. It does not represent latency, physical distance, or monetary cost.

## Limitations

- The empirical comparison uses one historical traffic-matrix snapshot.
- Traffic scaling scenarios are synthetic capacity stress tests.
- The LP assumes continuous fractional traffic splitting.
- Packet-level hashing, queueing delay, packet loss, and routing convergence are not modeled.
- Link-failure experiments assume traffic can be reoptimized after a failure.
- One physical-link failure disconnects the topology.

## Data Sources

- SNDlib: [Abilene Dynamic Traffic Matrices](https://sndlib.put.poznan.pl/dynamicmatrices.overview.action)
- FNSS: [Abilene Network Topology](https://github.com/fnss/fnss/blob/master/test/resources/abilene-topo.txt)
- Zhang et al. (2003): [Fast Accurate Computation of Large-Scale IP Traffic Matrices from Link Loads](https://doi.org/10.1145/885651.781053)

## License

This repository is provided for academic and research purposes.

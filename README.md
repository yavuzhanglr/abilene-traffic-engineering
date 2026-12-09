# Reproducible research package: Minimax Traffic Engineering in the Abilene Backbone Network

This package contains the paper, the exact CSV inputs used in the experiments, the Python implementation, automated tests, generated result CSVs, figures, and scripts that regenerate the numerical results and the IEEE paper tables.

## What is included

```text
abilene_project/
├── paper.tex                         # IEEE conference paper source
├── paper.pdf                         # compiled IEEE paper
├── graphical_abstract.png            # generated from experiment outputs
├── README.md
├── requirements.txt
├── data/
│   ├── traffic_matrix_20040302_1830.csv  # measured OD matrix (input)
│   ├── abilene_topology.csv              # topology, capacities, OSPF weights (input)
│   └── README.md                         # provenance, units, transformations, checksums
├── src/
│   ├── main.py                         # ECMP baseline, LP model, experiments, CSVs, figures
│   ├── generate_paper_tables.py        # generates LaTeX macros and tables from result CSVs
│   ├── make_graphical_abstract.py      # generates graphical abstract from result CSVs
│   └── reproduce.py                    # one-command end-to-end reproduction driver
├── tests/
│   └── test_model.py                   # input, LP result, and outage-classification tests
├── results/
│   ├── summary.csv
│   ├── link_utilization.csv
│   ├── traffic_scaling.csv
│   ├── n1_link_failures.csv
│   ├── run_metadata.json
│   ├── paper_macros.tex                # generated values used in paper prose/abstract
│   ├── table_normal.tex                # generated normal-operation table
│   ├── table_scaling.tex               # generated scaling table
│   ├── table_n1.tex                    # generated failure table
│   └── console_output.txt              # captured reproducibility run
└── figures/
    ├── abilene_topology.png
    ├── link_utilization_comparison.png
    ├── traffic_scaling_stress.png
    └── n1_failure_analysis.png
```

## Reproduce the results and paper

Python 3.10 or newer is recommended. From this directory:

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python src/reproduce.py --compile-paper
```

The driver performs the entire workflow in order:

1. `src/main.py` loads the two included input CSVs, validates them, solves the OSPF-weight ECMP flow-level baseline and the two-stage minimax LP, evaluates five demand-scaling cases and all 15 single physical-link failure cases, audits flow conservation/capacity constraints, and writes all result CSVs, metadata, and paper figures.
2. `src/generate_paper_tables.py` reads those result CSVs and writes the LaTeX macros and all three numerical tables used by `paper.tex`. Thus the paper's reported numerical values and tables are regenerated from the run outputs rather than retyped independently.
3. `src/make_graphical_abstract.py` creates the graphical abstract using the generated CSVs and metadata.
4. With `--compile-paper`, the driver compiles `paper.tex` twice using `pdflatex` to refresh cross-references and produce `paper.pdf`.
5. The complete command output is saved to `results/console_output.txt`.

If you do not have a LaTeX installation, omit `--compile-paper`; the experiment, result tables, and graphical abstract are still regenerated. The included `paper.pdf` remains available for reading.

## Run tests

```bash
python -m unittest discover -s tests -v
```

The tests check that the dataset contains all 132 directed OD pairs, the topology contains 30 directed arcs, the LP improves the peak-utilization result for the supplied snapshot, and the bridge outage is classified as disconnected.

## Main input data and scope

The traffic file is the measured Abilene OD matrix timestamped `2004-03-02 18:30`, with 132 directed demands in Mbps. The topology file contains 12 routers, 15 bidirectional links (30 directed arcs), capacities converted to Mbps, and the published OSPF weights. See `data/README.md` for exact source URLs, source details, caveats, and SHA-256 checksums.

**Scope:** this project uses one measured five-minute traffic matrix, not the complete 48,096-matrix archive. Uniform demand scaling is a synthetic capacity-headroom stress test; the N-1 cases are scenario-based rerouting experiments on the same measured traffic matrix. They are not additional measured traffic observations or time-series validation. SNDlib documentation warns that converted datasets may contain inaccuracies and missing intervals; preserve this caveat when discussing results.

## Model interpretation

The LP is a continuous multi-commodity flow model that allows fractional splitting of each OD demand over multiple routes. The baseline is a flow-level abstraction of equal splitting among all minimum-OSPF-cost next hops. The optimized routing is a centralized benchmark, not a packet-level simulation of router ECMP. The reported weighted path cost is Mbps multiplied by OSPF metric; it is not latency, distance, or monetary cost.

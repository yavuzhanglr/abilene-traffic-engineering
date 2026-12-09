# Data provenance and transformations

## Traffic matrix

- **Included file:** `traffic_matrix_20040302_1830.csv`
- **Timestamp:** `2004-03-02 18:30` (timezone not specified by the source)
- **Granularity:** 5 minutes
- **Units:** Mbps
- **Rows:** 132 directed, non-self origin--destination pairs
- **Total offered demand:** 3,915.294162 Mbps
- **Original XML snapshot:**
  `https://raw.githubusercontent.com/qarawlus/coordination-simulation/master/params/convert_traces/directed-abilene-zhang-5min-over-6months-ALL/demandMatrix-abilene-zhang-5min-20040302-1830.xml`

The XML metadata identifies the five-minute granularity, timestamp, Mbps units, and Yin Zhang as the original-data origin. The hosting repository README describes its sample XML files as examples from SNDlib. The CSV is a normalized transcription of the 132 XML demand elements, with columns `source`, `target`, and `demand_mbps`. No data augmentation or scaling is applied to the primary matrix.

The **original collection** is published on the official SNDlib dynamic-matrices page:

- `https://sndlib.put.poznan.pl/dynamicmatrices.overview.action`
- `https://sndlib.put.poznan.pl/download/abilene-rm.txt`
- Official native archive link listed by SNDlib:
  `https://sndlib.put.poznan.pl/download/directed-abilene-zhang-5min-over-6months-ALL-native.tgz`

SNDlib lists 48,096 matrices at five-minute granularity over six months. This project does **not** bundle or claim to process the full archive; it uses exactly one measured matrix. SNDlib's readme notes missing measurement intervals and possible conversion inaccuracies. Cite both SNDlib and the original traffic-matrix paper when using these data.

## Topology

- **Included file:** `abilene_topology.csv`
- **Routers:** 12
- **Physical links:** 15 bidirectional
- **Directed arcs:** 30
- **Capacities:** Mbps
- **Weights:** published OSPF weights

Source: `https://raw.githubusercontent.com/fnss/fnss/master/test/resources/abilene-topo.txt`.
The source file header states that capacities and OSPF weights correspond to April 10, 2003. Capacities are stated in kbps in the original topology file; the included CSV converts them to Mbps by dividing by 1,000. OSPF weights are retained as published integers. The topology CSV retains both directions of each link.

## Checksums

SHA-256:

- `traffic_matrix_20040302_1830.csv`: `e0b89bf3e67b35e6f09544c7fc490df6428073b6dd3f6677867b2e4ddb802af2`
- `abilene_topology.csv`: `29490ec2070a875e59c5b60af66fdc3e54119a045f4aaabcaab5e216374ba07b`

## Scope and reuse note

The included files are for academic reproducibility. The data source itself does not state a clear license in the pages used for this project. Preserve the original attribution, check the source's current terms before redistribution, and do not represent the GitHub mirror as the original publisher.

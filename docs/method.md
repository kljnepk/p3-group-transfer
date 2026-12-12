# Selection and transfer

Each model groups its eligible ports by technical profile and local topology. In the example graph, a port descriptor includes its type, distances to two ordered anchors, and degree. Ports advertise compatibility labels. The coordinator receives group descriptions, counts, availability and revisions. It accepts a pair of groups when every cross-group pair shares a label and at least two different port pairs are possible. The chosen batch is the smallest of the demand, stock and receiver capacity.

The group relation corresponds to a complete bipartite subgraph of the compatibility graph. P3 also handles local reservations, payload delivery and receipts. An existing transaction ID returns a saved result when its request matches. A new request against an obsolete generation is rejected. These are cooperative local processes with durable storage. An outage can leave a transaction pending. The example models discrete material flow. [Biclique enumeration in the graph literature](https://www.ijcai.org/Proceedings/2020/492)

## Selection experiment

Run `python3 -B compare.py`. Two sending and two receiving ports may each support X, Y, both or neither. Every sending port holds three units, each receiving port has four slots, and demand is six units. Each layout starts fresh.

| Policy | Layouts permitting a transfer | Sum of planned units |
| --- | ---: | ---: |
| P3 local group selection | 143 | 600 |
| Exhaustive search over compatible groups | 143 | 600 |
| One-label pool allowing a single pair | 207 | 770 |
| Central matching of individual pairs | 207 | 852 |

P3 admitted larger batches than the one-label pool in 16 layouts, the same quantity in 176 and smaller batches in 64. The central matcher can prescribe both endpoints. Group policies leave each model free to select its own endpoint. With up to five distinct local label sets per class and profile, P3 enumerates their unions. For larger classes it first checks single masks and groups with a shared label. When those fall short of demand, it tests a single mask from one model against all compatible masks in one class of the other model, in both directions. The owning model confirms the group and resolves its members again at reservation. Every feasible all-pairs group with at least two port pairs contains such a one-to-many or many-to-one relation. This covers existence for a fixed snapshot in the supported label model. With six senders A through F and two receivers accepting ABX and ABY, the bounded selector transferred four units. An exhaustive search admits six. [Wide-group checks](../evidence/r009-checks.json) The experiment measures initial batch size. Latency, integration effort and operating cost were outside its scope. [All 256 decisions](../evidence/selection.json)

## Reproduction

The release regression exercises 40 inherited checks and 67 additional tests (107 total), including wide-group cases, recovery, independent nodes, owner lifecycle, snapshots and the reference examples. `python3 -B demo.py --output local-run` preserves databases and traces. The tests and examples require only Python. Regenerating the optional figure with `python3 figures/render_cycle.py` also requires Matplotlib.

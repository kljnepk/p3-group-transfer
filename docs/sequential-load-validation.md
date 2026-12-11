# Sequential three-host load validation (E2-007)

The owner ran the standalone P3 implementation on three distinct physical computers on 10–11 December 2026 UTC. Source: Linux/x86-64, Python 3.12.3; coordinator: macOS/x86-64, Python 3.13.10; target: Linux/AArch64, Python 3.13.5. Two SSH forwards carried loopback TCP traffic. The runtime remained pinned to `9ff670834213a16d22b0aa3d998d8a72e647589a` (33 files).

A single client issued 240 fresh plans with demand one, completed each transfer, and immediately repeated the identical transfer request. There were 60 closed-loop cycles followed by 180 paced cycles with a minimum four-second start-to-start interval. No faults or concurrent clients were introduced.

| Metric (ms) | Closed-loop median | Closed-loop P95 | Paced median | Paced P95 |
| --- | ---: | ---: | ---: | ---: |
| Plan | 78.850 | 93.144 | 173.842 | 259.773 |
| Transfer | 229.178 | 279.544 | 250.076 | 318.690 |
| Same-ID replay | 1.066 | 1.729 | 1.092 | 1.814 |
| Full cycle | 309.574 | 369.423 | 435.851 | 562.334 |

The closed-loop phase completed 60 transfers and 60 replays in 19.419 seconds (3.090 completed transfers/s). The paced phase completed 180 transfers and replays in 717.486 seconds. Its offered load was deliberately limited. These results are not a saturation-capacity estimate. The two phases differ in pacing and execution order, so the observed latency difference does not isolate a cause.

All 240 transactions completed, and the runner reported 240 identical replays. The final owner audit extracts contain 240 exported source records and 240 available target records, with no active duplicate identity. All 240 payload hashes were also recomputed from the synthetic input representations. All 240 bundle hashes and receipts matched across the relevant audit extracts and the coordinator ledger. The original receipt was verified for SHA-256, CRC and exact coverage of eight manifest entries; all reported descriptive timing statistics were independently recalculated from the 240 samples (nearest-rank quantiles). Wall times are reported by the runner. Raw database files and physical hosts were not independently inspected.

[Sanitized measurement summary](../evidence/e2-007-sequential-load.json) includes the receipt and sample-file SHA-256 commitments, all four latency distributions (rounded to three decimals) and the scope. The original receipt with full timing samples and audit extracts remains private in the owner's archive.

## Reproduction outline

Follow [Independent nodes](independent-nodes.md) and [Three-host validation](three-host-validation.md). Create fresh stores with two compatible ports per role, capacity 120 on each port and 240 synthetic unit loads at the source. Sequentially issue a one-unit plan, execute and repeat the same request; measure each call and the full cycle with a monotonic clock. For the first 60 cycles introduce no deliberate delay, then space the next 180 cycle starts by at least four seconds. Check final owner-local inventories, canonical payload hashes, bundle hashes and transaction receipts. Do not equate replay latency with new-transfer latency or extrapolate a sustained capacity from this experiment.

This is a positive controlled sequential experiment, not evidence of concurrent execution, forced-fault reliability, sustained saturation, or industrial readiness. No runtime changes are part of this record.

# Concurrent-client validation (E2-008)

On 11 December 2026 UTC, the owner ran P3 on the three-host arrangement described in [E2-006](three-host-validation.md), with Linux/x86-64 source, macOS/x86-64 coordinator and Linux/AArch64 target. The runner verified all 33 files of the pinned runtime `9ff670834213a16d22b0aa3d998d8a72e647589a` on the participating hosts. No runtime changes were made.

The server is a single-threaded TCPServer. Client cycles overlap, but requests at each server are handled sequentially. This experiment measures client concurrency, contention and idempotence; it is not an experiment in parallel transaction execution.

## Workload

The source contained 176 synthetic units. Five phases used 1, 2, 4, 8 and 16 concurrent clients, in ascending order, with 32 distinct one-unit transfers per phase. Clients synchronized at the start of each wave, obtained fresh plans, transferred and replayed the exact same request. The same stores were retained across phases. Client cycle time includes plan, transfer, replay and local measurement/journal overhead. Peak observed overlap of client cycles matched each configured client count.

| Clients | Completed transfers/s | Cycle median (ms) | Cycle P95 (ms) | Replay median (ms) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 3.142 | 319.928 | 339.850 | 0.800 |
| 2 | 3.183 | 609.057 | 778.949 | 110.717 |
| 4 | 3.192 | 1250.927 | 1330.345 | 356.111 |
| 8 | 3.164 | 2519.326 | 2601.384 | 828.662 |
| 16 | 2.563 | 2855.616 | 6285.835 | 838.682 |

All 160 distinct transfers in these phases completed. The rates remained near 3.14–3.19/s through eight clients, while latency rose. At 16 clients the observed rate was 2.563/s. The fixed phase order, changing inventories, network conditions and scheduling are possible confounders. The measurements do not identify a causal bottleneck or establish maximum capacity.

## Resource contention and identical requests

Next, 16 clients submitted distinct one-unit transactions against one issued plan with only eight free target slots. Eight transfers completed and eight were terminally aborted with INSUFFICIENT_CAPACITY. The target audit contained eight corresponding cancellation fences. Then eight free slots were restored, and 16 clients submitted the same new transaction ID and plan. All 16 response objects were identical; the ledger and inventory contained one new completed transfer.

Final accounting: 176 initial units, 169 exported source records and 169 available target records, seven available source units, zero active duplicate cargo identities, zero capacity violations in the final audit. Four further checks were made against the owner audit extracts: all 169 delivered payload hashes, bundle hashes and receipts matched, and all eight aborted IDs were terminal without an attached exported bundle or receipt. The source and target audits reported database and foreign-key integrity, as did the coordinator audit.

[Sanitized measurement summary](../evidence/e2-008-concurrent-clients.json) links the original receipt and timing sample SHA-256 commitments to the result. The recipient verified the receipt CRC, SHA-256, exact nine-entry manifest coverage, all 192 timing rows and all 177 distinct transaction results, recomputed descriptive statistics and initial synthetic payload hashes, and compared the 16 same-ID responses. Exact replays in the distinct-ID workload were checked by the runner. These checks use audit extracts rather than direct access to raw databases or physical hosts.

The result supports correctness under this finite workload and observed resource contention. It is not a general concurrency proof, parallel-execution benchmark, long-duration or arbitrary-fault guarantee. Further profiling should separate coordinator processing, peer RPC time and queueing before changing the architecture.

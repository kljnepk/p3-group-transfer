# Runtime timing decomposition (E2-009)

On 11 December 2026 UTC, the owner repeated the [E2-008 concurrent-client workload](concurrent-client-validation.md) on three physical hosts against the pinned 33-file runtime `9ff670834213a16d22b0aa3d998d8a72e647589a`. A separate timing wrapper recorded dispatch wall/CPU time and nested RPC wall time. Runtime files and wire protocol were unchanged.

The receipt contains 192 client timing rows, 530 coordinator dispatches, 862 source dispatches and 695 target dispatches. Of these owner dispatches, 854 source and 685 target operations matched the ordered coordinator peer calls by role, operation, synthetic transaction ID and outcome. Local monotonic durations, not synchronized wall clocks, are used for matching time components. Nontransactional test operations are excluded from the relevant phase totals.

## Observations

The following are mean duration components per client cycle, in milliseconds; the last column is completed transfers per phase wall second.

| Clients | Coordinator dispatch | Nested peer RPC | Owner dispatch | Peer non-dispatch | Client non-dispatch | Transfers/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 305.141 | 295.909 | 109.421 | 186.488 | 1.914 | 3.245 |
| 2 | 305.900 | 297.733 | 112.865 | 184.868 | 307.700 | 3.251 |
| 4 | 298.958 | 290.146 | 111.362 | 178.783 | 900.449 | 3.329 |
| 8 | 310.710 | 303.439 | 115.481 | 187.958 | 2181.884 | 3.204 |
| 16 | 309.752 | 301.921 | 114.696 | 187.225 | 3905.785 | 2.609 |

For one client the mean coordinator dispatch was 305.141 ms, including 295.909 ms of nested RPC and 9.232 ms outside nested RPC. With 16 clients the corresponding dispatch remained about 310 ms per cycle, while the mean client-side non-dispatch residual reached 3905.785 ms. In this single-threaded implementation, the observations are consistent with serialized processing and queueing. The decomposition does not isolate a causal source of network or storage latency. The peer residual includes transport, handler framing and logging; the client residual includes waiting, connection handling and framing. Concurrent sums overlap and must not be interpreted as phase elapsed time.

## Integrity and scope

The experiment completed 169 distinct transfers and eight correct capacity refusals. Sixteen simultaneous same-ID requests produced identical responses for one delivery. The final audit reports 176 initial units, seven active at source and 169 active at target, with no active duplicate identity. All 169 transferred payload hashes, bundle hashes and receipts matched. The recipient independently checked the original receipt SHA-256, CRC and exact 13-entry manifest, recomputed descriptive timing statistics and matched all 1539 peer calls. These checks use audit extracts and traces rather than raw database files or direct inspection of physical hosts.

[Sanitized measurement summary](../evidence/e2-009-runtime-profile.json) retains the original receipt, samples, profiler and trace SHA-256 commitments. Private infrastructure data and raw traces remain in the owner's archive.

This is an instrumented, finite, fixed-order workload, not a causal throughput attribution or proof of general reliability. It motivates measuring overlap of independent peer reads while retaining existing ordering of state-changing operations, before considering transaction-level parallel execution.

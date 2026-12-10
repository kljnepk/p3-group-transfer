# Physical multi-host validation

## E2-005 — controlled two-host execution

On 10 December 2026 (UTC), the owner ran the standalone P3 implementation on two physical computers. The source and coordinator ran on macOS/x86-64; the target ran on Linux/AArch64. The experiment used existing authenticated SSH local forwarding to loopback-bound TCP services. The tested code was commit `9ff670834213a16d22b0aa3d998d8a72e647589a` (33 files); the receipt reports matching local, GitHub and remote source manifests.

The target received four synthetic loads from a source containing six. The test stopped at the durable OUTBOX checkpoint, closed the forwarding process, attempted to resume without a confirmed connection, checked the target through a separate SSH session, restarted that target, re-established the forwarding path and resumed the transfer. It then restarted the coordinator and repeated the same transaction request.

| Check | Observation |
| --- | --- |
| Source available / OUTBOX before outage | 2 / 4 |
| Resume while target tunnel was unavailable | PENDING, OUTBOX, NO_CONFIRMED_REPLY |
| Target service during outage | Still running; zero available loads |
| Reconnect and resume | DONE, four loads |
| Retry after coordinator restart | Identical result |
| Final source available / exported | 2 / 4 |
| Final target available | 4 |
| Matching payload hashes | 4/4 |
| Active duplicate cargo identities | 0 |

The private receipt archive was checked for CRC, SHA-256 and exact manifest coverage (6 entries), and the source and target audit records were cross-checked by cargo identity and payload hash. The receipt contains audit extracts generated from the owner-local SQLite stores, not the database files themselves. This is a validated record of an owner-run experiment, not an independent replication or direct inspection of the physical hosts.

[Sanitized result and synthetic payload audit](../evidence/e2-005-two-host.json). The SHA-256 commitment to the original private receipt is retained in that result. Network addresses, host aliases, machine identity hashes, credentials, process identifiers, private paths and raw logs are intentionally excluded.

### Reproduction outline

Use the standalone nodes described in [Independent nodes](independent-nodes.md), with the target on a separate authorized host and the source/coordinator on the first. Use a fresh two-port model per role, demand four, and a distinct transaction ID. Issue a plan through the coordinator; use its administrative test checkpoint at OUTBOX. Interrupt only the test target's forwarding process. Resume must remain pending at OUTBOX. Restart the same target store, reconnect and resume; then restart the same coordinator store and retry the original transfer. Compare terminal receipts and owner-local cargo identities and canonical payload hashes. Keep credentials and full databases out of the public record.

### Scope

This run establishes a positive result for one controlled two-host scenario under the cooperative-node assumptions. It does not establish a general availability guarantee, throughput, long-duration reliability, malicious-peer resistance or industrial readiness. The next validation separates all three roles onto three physical computers and tests additional failure points.

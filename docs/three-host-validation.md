# Three-host validation (E2-006)

On 10 December 2026 UTC, the owner ran P3 with its source, target and coordinator on three distinct physical computers. The source ran on Linux/x86-64 (Python 3.12.3), the coordinator on macOS/x86-64 (Python 3.13.10), and the target on Linux/AArch64 (Python 3.13.5). The services used two independently interruptible authenticated SSH forwards to loopback TCP. The receipt reports that all 33 source files matched the pinned GitHub revision `9ff670834213a16d22b0aa3d998d8a72e647589a` on the local and remote hosts.

## Controlled experiment

| Scenario | Checkpoint or condition | Observed outcome |
| --- | --- | --- |
| Source tunnel interruption | READY | PENDING; two source units remained reserved; restart and reconnect allowed delivery of two |
| Target tunnel interruption | OUTBOX | PENDING; two units remained in the source outbox; restart and reconnect allowed delivery of two |
| Change in target capacity/revision | Stale plan | ABORTED, STALE_GENERATION; no attached cargo or bundle; target cancellation fence recorded |
| Coordinator restart | DELIVERED | One unit finalized without another delivery |
| Final transfer and replay | Fresh plan | One more unit delivered; all four completed results and the refused result remained stable on retry |

Final accounting: six initial source units, zero active source units, six exported source records and six active target units. Six of six canonical payload hashes and four of four corresponding bundle hashes matched across the owner audit extracts. All four completed transaction receipts agreed with the coordinator ledger; the stale transaction was terminally aborted. No active duplicate cargo identity was found in the extracts.

[Sanitized result and hash audit](../evidence/e2-006-three-host.json) records the source receipt SHA-256, tested commit, checkpoints, transaction results and scope.

## Evidence scope

The original private receipt was checked for SHA-256, CRC and exact coverage of seven manifest entries. The source and target audit extracts were cross-checked with each other and the coordinator audit, including cargo identities, states, receipts and hashes. The physical hosts and raw SQLite database files were not independently inspected by the recipient of the archive. This is a checked record of an owner-run experiment, not an independent replication.

## Reproduction outline

Use the [independent-node setup](independent-nodes.md) on three authorized hosts with separate fresh stores and two SSH forwards. Use a two-port source with six synthetic loads and a target with eight initial slots. Run sequential transfers with demands of two, pausing at READY before interrupting the source tunnel and at OUTBOX before interrupting the target tunnel. Verify that pending transfers preserve reservations or outbox cargo, restart only the relevant node, reconnect and resume. Issue a further plan, reduce target free capacity to one and require the stale generation to be refused; issue a fresh plan, pause at DELIVERED and restart the coordinator before finalization. Restore sufficient free capacity and finish the final unit. Replay completed and aborted requests and audit all three durable stores.

The test used controlled restarts and explicit forwarding interruptions. It is not a power-loss, endurance, concurrent-load, general availability or adversarial-peer guarantee. No runtime changes are part of this evidence record.

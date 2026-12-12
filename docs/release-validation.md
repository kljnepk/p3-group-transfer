# Release validation and operational boundaries

The tested package was `1.0.0rc2`, SHA-256 `ab4e0493b6a1fe4d5f5060b5d78d1bd5e9af8fb05a704f683814da22c7e3fd33`. The proposed 1.0.0 package retains every RC2 Python runtime and test file byte-for-byte; packaging metadata, documentation and the public evidence summary change. The final package needs its own build/install verification. Do not describe the RC2 physical experiment as a separately executed 1.0.0 run.

| Environment | Python | SQLite | RC2 installed tests |
| --- | --- | --- | --- |
| macOS x86-64 | 3.13.10 | 3.53.4 | 107/107 |
| Linux x86-64 | 3.12.3 | 3.45.1 | 107/107 |
| Linux ARM64 | 3.13.5 | 3.46.1 | 107/107 |

The three-host experiment used fresh stores, independent installations, authenticated SSH forwarding, one source, one target and one coordinator. Twelve transfers (three per supported profile) exported and consumed 24 distinct representations. The experiment interrupted the source tunnel and killed the source after READY, interrupted the target tunnel and killed the target after OUTBOX, and killed the coordinator after DELIVERED. All resumed with the original transaction IDs. Owner requests and transfer results were replayed. The final three synthetic databases agreed on 12 terminal transactions, 24 payload digests and 24 owner receipts; no active duplicates or concrete local member IDs were found in the coordinator database. Counts and environment details are reported from the execution logs; the terminal database contents were independently inspected. [Aggregate data](../evidence/v1-rc2-acceptance.json).

A separate one-host experiment exercised all nine combinations of the three checkpoints and three node roles, on both Python 3.12 and 3.13 (18 controlled cases, 36 representations). All resumed successfully. It also checked 38 authorization cases and found that two deliberately mixed terminal snapshot sets were inconsistent despite individually valid archives. These are controlled synthetic scenarios, not measurements of power-loss safety, industrial capacity or adversarial behavior.

## Recovery and maintenance

A timeout is not a terminal abort. Persist the original request and transaction ID before submitting it. Retry the identical issued plan and ID or use `resume`/`recover` as documented in the node interface; do not invent a new ID to bypass uncertainty. Restart the original bound node with its original configuration and store. Reestablish SSH forwarding without changing identities. Check durable status before feeding or consuming additional units when a prior operation is uncertain. Keep credentials and owner-local stores private; never bypass the exclusive store lock or use an old copy as a new active node.

Snapshots are only for stopped standalone nodes. For a coordinated maintenance cut, quiesce external writers and new transfers, resolve outstanding transactions, stop all services, then capture each node separately and record their digests together with the configuration and identity inventory in a private location. The snapshot verifier checks individual archive/database integrity; it does not prove a global consistent cut. Do not activate a rollback, clone or mixed-time set. Reconcile all participants and external effects with the operator before any restoration. No automatic active restoration is provided.

## Limitations

The implementation is a reference for cooperative authenticated peers. RPC is unencrypted on loopback; SSH protects transit when correctly configured. No claim is made of Byzantine fault tolerance, hostile tenant isolation, payload confidentiality from the coordinator, crash safety under every possible disk failure, unattended high availability, global selection optimality, or atomicity with a physical actuator. There is no general schema migration/downgrade or history pruning policy; use fresh stores and monitor storage growth. Four representation profiles are currently supported. Bounded selection and message sizes are deliberate limits of this reference, not mathematical restrictions of the invention.

Reproduce the installed regression with `p3 verify`, the comparison with `p3 compare`, and the CLI examples with `p3 demo` and `p3 demo --scenario cycle`. For independent services and your own models see `independent-nodes.md` and `owner-integration.md`. Keep raw logs, configurations, credentials and databases out of public repositories.

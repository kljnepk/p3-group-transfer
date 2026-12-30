# P3 Group Transfer

P3 lets two simulation models agree on a transfer while each model chooses its own ports. In the [sorter example](evidence/cycle.json), the request is for seven units. The sorter and buffer transfer four through a group of two compatible exits and one entry.

The coordinator checks that every exit in one group works with every entry in the other. The groups must allow at least two different pairs. The smallest of the requested amount, available stock and receiving capacity sets the batch limit. Each model keeps its own port identifiers.

The examples cover simulated loads, process events and technical states. I have not yet deployed P3 commercially. [Compare P3 with your current rule for choosing ports](.github/README.md#research-and-commercial-collaboration).

## Install and reproduce

The wheel below is part of [v1.0.0](https://github.com/kljnepk/p3-group-transfer/releases/tag/v1.0.0). It ships under [PolyForm Noncommercial 1.0.0](https://github.com/kljnepk/p3-group-transfer/blob/v1.0.0/LICENSE). The [license in this checkout](LICENSE) has different patent terms.

Use CPython 3.12 or 3.13 on Linux/macOS, with SQLite, `venv` and `ensurepip`. On Debian/Ubuntu-derived systems the matching `python3-venv` package may be needed. No third-party runtime dependencies. Obtain the wheel from the corresponding release assets, verify its published SHA-256, and install into a fresh environment:

```sh
python3.12 -m venv ./p3-env
./p3-env/bin/python -m pip install --no-index --no-deps ./p3_group_transfer-1.0.0-py3-none-any.whl
./p3-env/bin/p3 --version
./p3-env/bin/p3 demo
./p3-env/bin/p3 demo --scenario cycle
./p3-env/bin/p3 compare
./p3-env/bin/p3 verify
```

To reproduce the archived wheel, use the [v1.0.0 source tree](https://github.com/kljnepk/p3-group-transfer/tree/v1.0.0). The builder checks the exact files from that release, including its original license. From that tree, run `mkdir dist` (use a fresh directory), then `python3.12 -B build_wheel.py --source . --output dist`. The builder uses a pinned allowlist, fixed ZIP metadata and uncompressed ZIP entries; it refuses changed reference files or an existing output. See [release validation and scope](docs/release-validation.md). `p3 path` locates the installed reference; do not write stores or configuration into it.

## Use your own models

- [Independent node setup and SSH forwarding](docs/independent-nodes.md): source, target and coordinator, private stores and distinct credentials.
- [Owner integration contract](docs/owner-integration.md): replenish source inventory, plan and transfer, read and consume delivered representations, replay receipts.
- [Offline snapshots](docs/offline-snapshots.md): inspect consistent backups of stopped individual nodes; never activate an old store independently.
- [Method and comparison](docs/method.md) and [implementation coverage](docs/coverage.md).

## Examples and evidence

The filing example delivers seven pallets, refuses a stale-generation request after a capacity change, then delivers two more. Replaying a committed transaction returns its saved receipt. The sorter example transfers four units without centrally assigning concrete endpoints.

![Three sorter exits by three buffer entries. The selected group contains S2 and S3 paired with T3. Both pairs are compatible. Four units are transferred.](figures/cycle.png)

In [256 two-by-two layouts](evidence/selection.json), P3 and exhaustive group search both admitted 143 layouts and planned 600 units in total. Central matching assigned individual pairs, admitted 207 layouts and planned 852 units. These figures measure the first planned batch. The [wider example](docs/method.md) shows where P3 also falls short of exhaustive group search.

The RC2 runtime and tests passed 107 checks after independent installation on each of three physical hosts (macOS x86-64, Linux x86-64, Linux ARM64). A controlled three-host workload completed 12 transfers, 24 representations and three process-kill recoveries. See [aggregate evidence](evidence/v1-rc2-acceptance.json) and [validation boundaries](docs/release-validation.md). Earlier experiments remain historical evidence for the earlier implementation, not performance claims for every installation.

## Scope

Research/reference software for cooperative, authenticated models, one source, one target and one coordinator. Use fresh stores, loopback-only RPC and authenticated SSH forwarding. No general active rollback, migration from historical stores, hostile-peer tolerance, arbitrary multi-party orchestration, real-time guarantees or exactly-once physical actuation. The coordinator does not need a member-to-member addressing table; it can receive payloads, and this is not a payload secrecy or anonymity guarantee.

## Provenance and collaboration

Piotr Wyszyński filed Polish patent application P.457188 on 1 October 2026 for group-based transfer between distributed emulation models. This is a technical implementation of one scalar embodiment, not a claim of patent grant or validity. [Citation metadata](CITATION.cff).

The code in this checkout is free for noncommercial use under the [software license](LICENSE). Commercial use requires a separate paid agreement negotiated and signed with Piotr Wyszyński in advance. The software license grants no patent rights. [Copyright notice](NOTICE)

The [v1.0.0 release](https://github.com/kljnepk/p3-group-transfer/releases/tag/v1.0.0), including the [Zenodo deposit](https://doi.org/10.5281/zenodo.25140237), retains its original [PolyForm Noncommercial 1.0.0 license](https://github.com/kljnepk/p3-group-transfer/blob/v1.0.0/LICENSE). Earlier distributions retain their original terms.

For research or licensing inquiries, email [kolejnaepoka@proton.me](mailto:kolejnaepoka@proton.me) with a non-confidential description of the models. Use [issues](https://github.com/kljnepk/p3-group-transfer/issues/new) for public technical questions.

# P3 Group Transfer

**Group-based coordination of distributed models — without a required one-to-one mapping between their execution elements.**

P3 enables independently operating emulation models to coordinate transfers even when the correspondence between their local interfaces is not unique. Instead of prescribing individual source–target pairs, P3 establishes a compatible group relation and derives an execution parameter from both groups' current technical state. Each model retains control over its own local selection and reservation.

Developed by **Piotr Wyszyński** · [ORCID](https://orcid.org/0009-0002-5311-5488) · Polish patent application **P.457188**, filed 1 October 2026.

**[Download v1.0.0 (source ZIP)](https://github.com/kljnepk/p3-group-transfer/releases/download/v1.0.0/p3-group-transfer-1.0.0-source.zip)** · **[Python installer (wheel)](https://github.com/kljnepk/p3-group-transfer/releases/download/v1.0.0/p3_group_transfer-1.0.0-py3-none-any.whl)** · [SHA-256 checksums](https://github.com/kljnepk/p3-group-transfer/releases/download/v1.0.0/SHA256SUMS.txt) · **[Zenodo / Cite this software](https://doi.org/10.5281/zenodo.25140237)** · [Release notes](https://github.com/kljnepk/p3-group-transfer/releases/tag/v1.0.0)

[How it works](#how-p3-works) · [Quick start](#quick-start) · [Validation](#what-has-been-validated) · [Research and commercial collaboration](#research-and-commercial-collaboration)

## The problem

Independently designed models may use different local interface identifiers and admit several technically valid ways of transferring a load, a process event or a technical-state representation. A coordinator using explicit endpoint assignments must resolve a particular correspondence before execution.

P3 addresses a different coordination objective: **can a transfer be authorized at group level so that each model can independently choose its local execution elements?** The reference implementation answers this question for its supported compatibility model and cooperative execution protocol.

## How P3 works

```mermaid
flowchart LR
    S["Source model<br/>local group and available stock"]
    C["P3 coordinator<br/>compatible group relation<br/>execution limit q"]
    T["Target model<br/>local group and available capacity"]
    S -->|"group offer"| C
    T -->|"group offer"| C
    C -->|"source group and q"| S
    C -->|"target group and q"| T
    S --> SL["Source chooses and reserves<br/>its own local elements"]
    T --> TL["Target chooses and reserves<br/>its own local elements"]
```

*Planning and local selection; payload delivery and recovery are handled by the execution protocol, not depicted in this diagram.*

For source group S and target group T, their Cartesian product must be contained in the admissibility relation: every cross-group pair must be compatible. At least two distinct pairs must be possible. For example, two eligible source elements and two compatible target elements permit four different pair choices; P3 does not require the coordinator to select one of those four pairs.

The scalar execution limit in v1.0.0 is constrained by demand, available source stock and target capacity. Local reservations, revision checks, durable transaction receipts and recovery support execution without a central member-to-member addressing table.

This is not a claim that group compatibility itself is a new graph-theoretic concept, that all coordination problems can be solved this way, or that P3 universally outperforms central matching. The technical focus is coordination with independent local choice under a safe group relation.

[Technical method and comparisons](../docs/method.md) · [Implementation coverage](../docs/coverage.md)

## Quick start

The reference package is available for CPython 3.12 and 3.13 on Linux/macOS, with SQLite, venv and ensurepip. No third-party runtime dependencies. Download the wheel and checksums from the release above to the same directory. Verify the wheel against the published SHA-256 value:

```sh
shasum -a 256 p3_group_transfer-1.0.0-py3-none-any.whl
```

On Linux, use `sha256sum p3_group_transfer-1.0.0-py3-none-any.whl` if `shasum` is unavailable. Compare the result with the wheel's entry in `SHA256SUMS.txt` before installing.

```sh
python3.12 -m venv ./p3-env
./p3-env/bin/python -m pip install --no-index --no-deps ./p3_group_transfer-1.0.0-py3-none-any.whl
./p3-env/bin/p3 --version
./p3-env/bin/p3 demo
./p3-env/bin/p3 verify
```

Use python3.13 instead if that is your installed supported interpreter. On Debian/Ubuntu-derived Linux, the matching python3-venv package may be required.

To run directly from source, extract the versioned source ZIP and follow its [frozen v1.0.0 README](https://github.com/kljnepk/p3-group-transfer/blob/v1.0.0/README.md). For exact reproduction, use the release tag or archive, not an arbitrary future revision of main.

## What has been validated

| Result | Scope |
| --- | --- |
| 107/107 tests | Installed final 1.0.0 on macOS, separately on Python 3.12 and 3.13 |
| 321/321 tests | RC2 installed on three physical hosts: macOS x86-64, Linux x86-64 and Linux ARM64 |
| 18/18 recovery cases | Controlled single-host process termination and recovery, across two interpreters |
| 12 transfers / 24 units | Three-host RC2 experiment with three controlled process-kill recoveries; zero active duplicates in audited final stores |
| 256 layouts | Reproducible selection experiment, including comparisons with exhaustive group search and central matching |

The final 1.0.0 wheel retains the RC2 Python runtime and tests byte-for-byte. The three-host and recovery experiments were executed with RC2, not repeated as separate physical 1.0.0 experiments. Final 1.0.0 installation and regression were verified on macOS before publication.

In the 256-layout experiment, P3 and exhaustive group search admitted 143 layouts and planned 600 units, while central matching admitted 207 and planned 852. A wider counterexample also establishes that the bounded P3 selector is not always optimal. These experiments characterize trade-offs; they do not establish throughput superiority.

[Aggregate validation evidence](../evidence/v1-rc2-acceptance.json) · [Experiment protocols and limitations](../docs/release-validation.md) · [Final release record](https://github.com/kljnepk/p3-group-transfer/releases/tag/v1.0.0)

## Research and application directions

The following are candidate research directions, not validated industrial deployments:

- **Distributed simulation and co-simulation:** determine when group-level agreements reduce the need for explicit interface correspondence.
- **Digital twins and independently developed models:** investigate how local autonomy affects integration and reconfiguration.
- **Material-flow and industrial interoperability:** evaluate group-based transfer in alternative routing, buffering and handoff scenarios.
- **Distributed coordination research:** compare local choice, admissibility, information disclosure and execution efficiency with alternative coordination methods.

P3 currently implements one source, one target and one coordinator, four representation profiles, cooperative authenticated peers and a scalar execution parameter. It is not a general-purpose simulation platform, safety-certified industrial controller, arbitrary multi-party orchestrator or payload-confidentiality protocol. Physical-actuator atomicity, hostile-peer tolerance, general database migration and automatic active rollback are outside this release.

## Integration and documentation

| Start here | Content |
| --- | --- |
| [Independent nodes](../docs/independent-nodes.md) | Separate services, local stores and SSH forwarding |
| [Owner integration](../docs/owner-integration.md) | Supply, transfer, read and consume representations; durable receipts |
| [Offline snapshots](../docs/offline-snapshots.md) | Stopped-node backups and verification; no automatic active restoration |
| [Method](../docs/method.md) | Group selection, baseline comparison and counterexamples |
| [Release validation](../docs/release-validation.md) | RC2 experimental record, recovery and operational boundaries |
| [v1.0.0 source and release](https://github.com/kljnepk/p3-group-transfer/releases/tag/v1.0.0) | Frozen software, build procedure and reproducibility |

## Research and commercial collaboration

P3 is an independently developed research technology. Its author welcomes independent evaluation, scientific collaboration, comparative experiments, integration feasibility studies and discussions of commercial licensing.

- **Researchers:** propose a reproducible question, comparison, or independent replication.
- **Engineering and R&D teams:** describe the application at a non-confidential level, including the kinds of models and the coordination problem.
- **Commercial partners:** contact the author to negotiate a paid license before commercial evaluation, pilot integration or deployment of the current code.

**Direct contact for research and commercial collaboration:** [kolejnaepoka@proton.me](mailto:kolejnaepoka@proton.me).

Please keep initial inquiries non-confidential; agree on appropriate confidentiality arrangements before exchanging proprietary models, unpublished inventions or confidential business information. For public technical questions and reproducibility reports, [open a GitHub issue](https://github.com/kljnepk/p3-group-transfer/issues/new). Never post confidential data or credentials in a public issue.

**Author:** Piotr Wyszyński · [ORCID profile](https://orcid.org/0009-0002-5311-5488) · [Citation metadata](../CITATION.cff).

## Intellectual property and license

Polish patent application P.457188 was filed on 1 October 2026. A filing is not a grant or a determination of validity or scope. The released software is a reference implementation of one scalar embodiment.

The code in this checkout is free for noncommercial use under the [software license](../LICENSE). Commercial use requires a separate paid agreement negotiated and signed with Piotr Wyszyński in advance. The software license grants no patent rights. [Copyright notice](../NOTICE)

The [v1.0.0 release](https://github.com/kljnepk/p3-group-transfer/releases/tag/v1.0.0), including the [Zenodo deposit](https://doi.org/10.5281/zenodo.25140237), retains its original [PolyForm Noncommercial 1.0.0 license](https://github.com/kljnepk/p3-group-transfer/blob/v1.0.0/LICENSE). Earlier distributions retain their original terms.

## Version and citation

Wyszyński, P. (2026). *P3 Group Transfer* (Version 1.0.0) [Computer software]. Zenodo. [https://doi.org/10.5281/zenodo.25140237](https://doi.org/10.5281/zenodo.25140237)

This repository landing page is maintained separately from the immutable release artifacts. The original root README and versioned source files remain available for exact reproduction.

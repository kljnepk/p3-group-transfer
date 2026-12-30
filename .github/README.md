# P3 Group Transfer

A simulated sorter has seven units to send to a buffer. Two exits, S2 and S3, can both feed entry T3. P3 approves a batch of **four units**. The sorter decides how to use its two exits. The coordinator never has to assign an exit to each unit.

[See the recorded transfer](../evidence/cycle.json) or run `./p3-env/bin/p3 demo --scenario cycle` after installation.

![The selected group connects sorter exits S2 and S3 to buffer entry T3. Four units move.](../figures/cycle.png)

Developed by **Piotr Wyszyński** · [ORCID](https://orcid.org/0009-0002-5311-5488) · Polish patent application **P.457188**, filed 1 October 2026.

**[Download v1.0.0 (source ZIP)](https://github.com/kljnepk/p3-group-transfer/releases/download/v1.0.0/p3-group-transfer-1.0.0-source.zip)** · **[Python installer (wheel)](https://github.com/kljnepk/p3-group-transfer/releases/download/v1.0.0/p3_group_transfer-1.0.0-py3-none-any.whl)** · [SHA-256 checksums](https://github.com/kljnepk/p3-group-transfer/releases/download/v1.0.0/SHA256SUMS.txt) · **[Zenodo / Cite this software](https://doi.org/10.5281/zenodo.25140237)** · [Release notes](https://github.com/kljnepk/p3-group-transfer/releases/tag/v1.0.0)

**Before you download** · The v1.0.0 ZIP, wheel and Zenodo archive use [PolyForm Noncommercial 1.0.0](https://github.com/kljnepk/p3-group-transfer/blob/v1.0.0/LICENSE). The [license for this checkout](../LICENSE) differs, including its patent terms. Check the license supplied with the copy you use.

[How it works](#how-p3-works) · [Quick start](#quick-start) · [Validation](#what-has-been-validated) · [Compare first batches with your own models](#research-and-commercial-collaboration)

## How P3 works

Each model knows its own ports. The coordinator checks the groups. Every exit in the sending group must work with every entry in the receiving group, and there must be at least two possible pairs. That lets each model choose locally.

The batch cannot exceed the request, the available stock or the free space at the receiving end. Each model reserves its own ports. If the reply is lost after delivery, the receiver can return the receipt it already saved.

This freedom has a cost. A coordinator that assigns individual pairs can sometimes move more in the first batch. [See the comparison across 256 layouts](#what-has-been-validated).

[Technical method and comparisons](../docs/method.md) · [Implementation coverage](../docs/coverage.md)

## Quick start

The reference package is available for CPython 3.12 and 3.13 on Linux/macOS, with SQLite, venv and ensurepip. No third-party runtime dependencies. Download the wheel and checksums from the release above to the same directory. Check the wheel against the published SHA-256 value before installing it.

```sh
shasum -a 256 p3_group_transfer-1.0.0-py3-none-any.whl
```

On Linux, use `sha256sum p3_group_transfer-1.0.0-py3-none-any.whl` if `shasum` is unavailable. Compare the result with the wheel's entry in `SHA256SUMS.txt` before installing.

```sh
python3.12 -m venv ./p3-env
./p3-env/bin/python -m pip install --no-index --no-deps ./p3_group_transfer-1.0.0-py3-none-any.whl
./p3-env/bin/p3 --version
./p3-env/bin/p3 demo --scenario cycle
./p3-env/bin/p3 compare
./p3-env/bin/p3 verify
```

Use python3.13 instead if that is your installed supported interpreter. On Debian/Ubuntu-derived Linux, the matching python3-venv package may be required.

To reproduce v1.0.0 from source, extract the release ZIP and follow the [instructions for that release](https://github.com/kljnepk/p3-group-transfer/blob/v1.0.0/README.md).

## What has been validated

| Result | Scope |
| --- | --- |
| 107/107 tests | Installed final 1.0.0 on macOS, separately on Python 3.12 and 3.13 |
| 321/321 tests | RC2 installed on three physical hosts (macOS x86-64, Linux x86-64 and Linux ARM64) |
| 18/18 recovery cases | Controlled single-host process termination and recovery, across two interpreters |
| 12 transfers / 24 units | Three-host RC2 experiment with three forced stops and recoveries. Final stores had zero active duplicates. |
| 256 layouts | Reproducible selection experiment, including comparisons with exhaustive group search and central matching |

The Python runtime and tests in the final 1.0.0 wheel are byte-for-byte identical to RC2. The three-host and recovery results come from RC2. The final release was installed and tested separately on macOS only.

In the [256 two-by-two layouts](../evidence/selection.json), P3 and exhaustive group search both admitted 143 layouts and planned 600 units. Restricting P3 to a single shared label yielded 554 units. Allowing different labels across compatible pairs increased the batch in 20 layouts and left it unchanged in 236.

Central matching can choose individual pairs. It admitted 207 layouts and planned 852 units. A [larger example](../docs/method.md) also shows where the bounded P3 selector falls short of exhaustive group search. These numbers measure the first planned batch. The experiment did not measure throughput.

[Aggregate validation evidence](../evidence/v1-rc2-acceptance.json) · [Experiment protocols and limitations](../docs/release-validation.md) · [Final release record](https://github.com/kljnepk/p3-group-transfer/releases/tag/v1.0.0)

## Scope of the simulation

This is a research implementation. The tests use one source model, one target model and one coordinator. I have not deployed P3 commercially.

The models cooperate and authenticate each other. The coordinator can see payloads. Version 1.0.0 supports four representation profiles and one quantity per transfer. It offers no guarantees for physical actuators, hostile participants or real-time control. It does not automate live rollback or general database migration.

## Integration and documentation

| Start here | Content |
| --- | --- |
| [Independent nodes](../docs/independent-nodes.md) | Separate services, local stores and SSH forwarding |
| [Owner integration](../docs/owner-integration.md) | Supply and transfer data, read receipts and consume deliveries |
| [Offline snapshots](../docs/offline-snapshots.md) | Verify backups of stopped nodes. Automatic live restoration is unsupported. |
| [Method](../docs/method.md) | Group selection, baseline comparison and counterexamples |
| [Release validation](../docs/release-validation.md) | RC2 experimental record, recovery and operational boundaries |
| [v1.0.0 source and release](https://github.com/kljnepk/p3-group-transfer/releases/tag/v1.0.0) | Frozen software, build procedure and reproducibility |

## Research and commercial collaboration

Can each model choose its own ports and still meet your minimum batch size? [Email me](mailto:kolejnaepoka@proton.me) a short description of your two models, who chooses the ports today and the smallest useful first batch. A sketch with made-up labels and quantities is enough.

We can compare P3 with your current rule in a [local simulation](../docs/independent-nodes.md#one-host-setup). Both start with the same demand, stock, receiving capacity and compatible port pairs. We’ll repeat the comparison with one receiving port unavailable. For each case, I’ll report who selects the ports, the first planned quantity and the reason for any refusal. Throughput would require a separate test.

For a commercial evaluation, pilot or deployment outside the supplied terms, agree on a paid license with the author before using the software.

Please keep the first message non-confidential. We can agree on confidentiality before exchanging proprietary models or unpublished results. Use [GitHub issues](https://github.com/kljnepk/p3-group-transfer/issues/new) for public technical questions and reproducibility reports.

**Author:** Piotr Wyszyński · [ORCID profile](https://orcid.org/0009-0002-5311-5488) · [Citation metadata](../CITATION.cff).

## Intellectual property and license

Polish patent application P.457188 was filed on 1 October 2026. A filing is not a grant or a determination of validity or scope. The released software is a reference implementation of one scalar embodiment.

The code in this checkout is free for noncommercial use under the [software license](../LICENSE). Commercial use requires a separate paid agreement negotiated and signed with Piotr Wyszyński in advance. The software license grants no patent rights. [Copyright notice](../NOTICE)

The archived releases [v1.0.0](https://github.com/kljnepk/p3-group-transfer/blob/v1.0.0/LICENSE) and [v0.1.0](https://github.com/kljnepk/p3-group-transfer/blob/v0.1.0/LICENSE) retain PolyForm Noncommercial 1.0.0, including its patent provisions. The [Zenodo deposit](https://doi.org/10.5281/zenodo.25140237) corresponds to v1.0.0.

## Version and citation

For the archived release only, use the following citation.

Wyszyński, P. (2026). *P3 Group Transfer* (Version 1.0.0) [Computer software]. Zenodo. [https://doi.org/10.5281/zenodo.25140237](https://doi.org/10.5281/zenodo.25140237)

For reproducibility, cite the release you ran or record the exact Git commit of your checkout.

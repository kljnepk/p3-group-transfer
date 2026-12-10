# P3 Group Transfer

P3 moves simulated loads between independently running models of a material-handling system. A sorter chooses its own exit and a buffer chooses its own entry. The coordinator selects compatible groups and sets the batch size. Each model keeps its own port identifiers.

## Run the sorter example

From the repository root, use Python 3.12 or 3.13. The simulation uses the standard library.

```sh
python3 -B demo.py --scenario cycle
```

Two exits, S2 and S3, can both feed entry T3. Either local choice works. The run transfers four units and reports the selected ports and the full compatibility matrix. [Recorded result](evidence/cycle.json)

![Three sorter exits by three buffer entries. The selected group contains S2 and S3 paired with T3. Both pairs are compatible. Four units are transferred.](figures/cycle.png)

## What happens on a retry?

Run `python3 -B demo.py`. Seven pallets arrive. After the receiver loses capacity, it rejects the old plan and accepts two more pallets under a new plan. Retrying the original request returns its saved receipt. The receiver finishes with nine distinct pallets. [Transaction record](evidence/example.json)

## How does group selection compare?

P3 and exhaustive group search chose the same batch size on all 256 two-by-two layouts. Both admitted transfers in 143 layouts. A central planner that can assign individual pairs admitted transfers in 207. On a wider layout P3 transferred four units where exhaustive search admitted six. [Comparison and limits](docs/method.md)

Run `python3 -B verify.py` to check the reference implementation. [Implementation and tests for claims 1–12](docs/coverage.md)

## Physical multi-host validation

A controlled two-computer experiment preserved the transferred loads through an SSH tunnel outage, target restart and coordinator restart. [Experiment protocol, results and limits](docs/multihost-validation.md)

## Provenance

Piotr Wyszyński filed Polish patent application P.457188 on 1 October 2026 for group-based transfer between distributed emulation models. [Citation](CITATION.cff)

## License

[PolyForm Noncommercial 1.0.0](LICENSE). Commercial use outside these terms requires a separate agreement.

## Contact

If you’d like to collaborate on P3, [open an issue in this repository](https://github.com/kljnepk/p3-group-transfer/issues/new).

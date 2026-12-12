# Private offline node snapshots

Use a fresh private directory (mode 0700) for backups. Stop the standalone node
cleanly before creating a snapshot. The command uses the same exclusive store
lock as `p3 node serve`; it refuses a running standalone node. Never operate a
legacy supervised service against a standalone store, or manipulate SQLite
using other writers while maintenance is in progress.

```sh
umask 077
mkdir -m 700 ./private-backups
p3 snapshot create --directory ./local-run/independent/source --output ./private-backups/source.zip
p3 snapshot verify --archive ./private-backups/source.zip
```

The snapshot contains exactly a SQLite backup, the durable node binding, and a
manifest with byte counts, SHA-256 digests and an audit summary. SQLite's backup
API includes committed WAL data, and the snapshot is checked with
`integrity_check` and `foreign_key_check`. A snapshot can retain nonterminal
transactions; it is not evidence that a transfer is complete. There is no
configuration file or credential export in this command. The database and
binding contain private model information and transaction/receipt history.
Store the archive privately, with appropriate encrypted storage and backups.
The manifest detects accidental corruption, not malicious replacement of the
whole archive. Record its independent SHA-256 in a trusted inventory.

The command writes a new archive without replacing an existing file. `verify`
reads it and uses a temporary inspection database; it cannot start a service.
It does not replace a node store and does not provide active restoration.
Separate node snapshots do not establish a coordinated distributed checkpoint.
Do not roll back one node or activate a copied identity: later transactions
and external effects may not be represented in a snapshot. A supported active
recovery procedure needs coordinated reconciliation and a defined failure
model; this release does not provide one. Credentials must be retained
separately according to the owner's security policy. No changes are made to
the P3 relation selector, wire protocol or execution state machine.

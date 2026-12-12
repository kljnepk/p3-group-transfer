# Independent nodes

`p3_node.py` starts a source, target or coordinator as a standalone service. Each role owns a private directory and durable SQLite state. The original supervised service remains available. Standalone nodes require no parent control pipe, use fixed IPv4 loopback ports and have no laboratory lifetime limit. They stop on SIGTERM, SIGINT or an authenticated administrative shutdown.

## One-host setup

From the repository root, provision a fresh local experiment with Python 3.12 or 3.13. Choose other free ports if necessary. This example refuses to overwrite an existing experiment.

```sh
umask 077
python3 -B - <<'PY'
import json, os, secrets
from pathlib import Path
from demo import model
os.umask(0o077)
root = Path('local-run/independent')
root.mkdir(mode=0o700, parents=True, exist_ok=False)
roles = {'source': 18731, 'target': 18732, 'coordinator': 18733}
cfg = {r: {'role': r, 'instance_id': secrets.token_hex(32),
           'token': secrets.token_hex(32), 'admin_token': secrets.token_hex(32)}
       for r in roles}
for role in ('source', 'target'):
    cfg[role]['model'] = model(role, 2)
def endpoint(r):
    return {'host': '127.0.0.1', 'port': roles[r], 'role': r,
            'model_id': 'coordinator' if r == 'coordinator' else cfg[r]['model']['model'],
            'instance_id': cfg[r]['instance_id'], 'token': cfg[r]['token']}
cfg['coordinator']['peers'] = {r: endpoint(r) for r in ('source', 'target')}
for r in roles:
    (root/r).mkdir(mode=0o700)
    with (root/(r+'.json')).open('x') as f:
        json.dump(cfg[r], f)
with (root/'client.json').open('x') as f:
    json.dump(endpoint('coordinator'), f)
with (root/'demand.json').open('x') as f:
    json.dump({'profile': 'pallet-json-v1', 'demand': 4}, f)
PY
```

Start one service in each of three terminals:

```sh
python3 -B p3_node.py serve --directory local-run/independent/source --config local-run/independent/source.json --port 18731
python3 -B p3_node.py serve --directory local-run/independent/target --config local-run/independent/target.json --port 18732
python3 -B p3_node.py serve --directory local-run/independent/coordinator --config local-run/independent/coordinator.json --port 18733
```

In a fourth terminal, issue and execute a plan:

```sh
umask 077
python3 -B p3_node.py call --endpoint local-run/independent/client.json --op plan --params local-run/independent/demand.json > local-run/independent/plan.json
python3 -B - <<'PY'
import json
from pathlib import Path
root = Path('local-run/independent')
with (root/'transfer.json').open('x') as f:
    json.dump({'txn_id': 'T1', 'plan': json.loads((root/'plan.json').read_text())}, f)
PY
python3 -B p3_node.py call --endpoint local-run/independent/client.json --op transfer --params local-run/independent/transfer.json
```

The expected transfer is four units. Stop and restart the target and coordinator using their original commands and directories. Repeating the last client command returns the same saved receipt, not another delivery. Do not initialize the example again over its state.

## Separate hosts

Provision a fresh unique instance identifier and distinct RPC and administrative tokens per node. Deploy only the source configuration to its owner and only the target configuration to its owner. The coordinator needs its own configuration and the two peer endpoints, including their ordinary RPC tokens and instance identifiers. It does not need the models' administrative tokens, private graphs or SQLite files. Never commit credentials or runtime directories.

The services deliberately bind only to `127.0.0.1`. To reach them across machines, use authenticated, encrypted point-to-point forwarding, for example OpenSSH local forwards established on the coordinator host with independently verified SSH host keys:

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:28731:127.0.0.1:18731 source-user@source-host
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:28732:127.0.0.1:18732 target-user@target-host
```

Replace the host/user placeholders with authorized hosts. Keep both forwards running. The coordinator's peer endpoint ports must then be 28731 and 28732, rather than the remote services' listening ports. Reconnect failed tunnels without changing persistent node identities or transaction IDs. Do not expose the unencrypted application RPC protocol directly to the LAN or internet, and do not disable SSH host-key verification. Keep credential files at mode 0600 and state directories at 0700 on local filesystems. Restrict SSH account access separately.

## Durable binding and scope

A persistent binding records the role, node instance identifier and, for the coordinator, the two peer model/instance identities. Each request carries the expected node identifier. A mismatched identifier is rejected before dispatch, even with the correct token. Changing a listen/forwarding port or rotating a token does not change the durable identity; changing a bound model or peer identity is refused. A nonblocking advisory file lock prevents a second standalone process from using the same store. Do not run legacy supervised services against standalone stores or place SQLite state on an unsupported network filesystem.

An existing unbound database and a bound directory with a missing database are refused. There is no automatic conversion of historical laboratory stores or recovery from deleted files. A crash during first initialization before writing the binding requires operator review; it is not permission to erase and reinitialize state. Never reuse an instance identifier for a different database. The binding is not cryptographic proof against a malicious peer or a cloned/restored database, and the lock is not a distributed lease.

This mode retains the cooperative-peer and single-writer assumptions of the reference. SSH handles transport protection when configured correctly; Owner operations require administrative credentials. Controlled physical multi-host validation is documented in `release-validation.md`. Hostile-peer resistance, replication, active restore fencing and unattended supervision are outside scope. The group-selection algorithm and current resource bounds are unchanged.

`python3 -B -m unittest -v tests.test_independent_nodes` runs the standalone-node tests using real separate processes on a single host. `python3 -B verify.py` includes them in the complete regression suite.

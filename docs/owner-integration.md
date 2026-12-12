# Owner-local integration contract

The existing scalar group relation, selection, reservation, export, delivery,
finalization and recovery protocol is retained. The new interface lets an
external model feed new units into the source and acknowledge removal of
received units at the target, through authenticated, owner-local RPC. No
coordinator needs a list of private element identifiers for these operations.

## Model configuration and client access

Use the separate nodes and private configuration files described in
`independent-nodes.md`. Configure each model with its own local element IDs,
profiles, capacities, topology nodes/edges, ordered anchors and compatibility
labels. The source can start with `items: []` and be replenished; the target
starts empty. The initialization config must remain unchanged across restart.
Source/target roles and stable instance IDs must match their endpoints. Use
fresh directories; migration from earlier stores is not supported. See the
offline snapshot guide for backup boundaries. Do not downgrade a store
that has recorded consumption to RC0 or delete the history tables.

Invoke the following operations on the relevant model's endpoint, using an
owner-only endpoint file with its administrative token. Never give these
credentials to the coordinator, and never write directly to SQLite. Example
from the source tree (or use `p3 node call` when packaged):

```sh
python3 -B p3_node.py call --endpoint source-admin.json --admin --op owner.add --params add.json
python3 -B p3_node.py call --endpoint target-admin.json --admin --op owner.list
python3 -B p3_node.py call --endpoint target-admin.json --admin --op owner.consume --params consume.json
```

To adapt the one-host example in `independent-nodes.md` to an initially empty
source, set `cfg['source']['model']['items'] = []` before writing the
configuration files. Before starting services, also write owner endpoints in
the private setup script, after `endpoint()` is defined:

```python
for r in ('source', 'target'):
    with (root/(r+'-admin.json')).open('x') as f:
        json.dump(dict(endpoint(r), admin_token=cfg[r]['admin_token']), f)
```

Keep these files local to their respective owners; the shared-folder example
is for a single trusted operator, not cross-owner credential isolation.
Use their actual paths in the commands above. Feed data with `owner.add`
before planning; after a transfer completes, use `owner.list` to obtain the
payload digest, then submit `owner.consume` with a fresh operation ID.

All JSON parameter and endpoint files must be owned by the caller and private
(mode 0600). Endpoints remain bound to loopback; authorized SSH forwarding is
used for cross-host operation. The ordinary peer token must not permit any
`owner.*` operation. This is the existing cooperative trust model, not an
adversarial multi-tenant API. Local owner RPC logs contain private inventory
and must never be published (including the historically named `public_rpc.jsonl`).

| Operation | Role | Request | Result |
| --- | --- | --- | --- |
| `owner.add` | source | `op_id`, list `items` of member_id/profile/payload | committed local receipt |
| `owner.list` | either | optional `after`, `limit` | available items with local IDs and canonical payload digests, next_after |
| `owner.consume` | target | `op_id`, list `items` of cargo_id/payload_digest | committed local receipt |
| `owner.receipt` | either | `op_id` | saved committed receipt or NOT_FOUND |

`add.json` example (replace the member ID by one from the source owner's
configuration):

```json
{"op_id":"ADD_001","items":[{"member_id":"source_port_a","profile":"pallet-json-v1","payload":{"cargo_id":"CARGO_001","kind":"pallet","units":1}}]}
```

`consume.json` must contain the actual digest returned by `owner.list`:

```json
{"op_id":"CONSUME_001","items":[{"cargo_id":"CARGO_001","payload_digest":"<digest from owner.list>"}]}
```

The coordinator continues using `plan`, `transfer`, `resume`, `recover`, and
`state`. Its normal endpoint has no owner administrative credentials. An
adapter must persist the operation ID and exact request before sending a
mutation, and the transaction ID and issued plan before sending `transfer`.
A lost reply is uncertainty, not failure; retry with the exact request and
same ID. Same ID with different request is refused. Receipt and local changes
are committed atomically. Failed local mutations leave no committed receipt
or partial change. `NOT_FOUND` means no committed owner operation observed;
it is not a terminal decision. Reuse an ID only with the same operation and
request. Order of JSON object keys does not matter; list order does.

The owner allocates source inputs to its own ports. Source capacity includes
AVAILABLE, RESERVED and OUTBOX; exported history no longer occupies capacity.
Only delivered AVAILABLE target items can be consumed. The original delivery
receipt and a permanent consumed-identity record survive consumption; later
redelivery of the same identity under a different transaction is refused.
Use globally unique cargo IDs and never reuse a consumed/exported ID. Stock
changes do not change the topology generation; normal prepare rechecks current
resources, and prior issued plans retain the original revision rules.

`owner.list` is paginated by cargo ID (maximum 64 per call). It is not a
snapshot spanning pages. Mutations contain at most 64 items per call. Payload
profiles and all existing graph/group/batch/transport bounds remain those of
the reference (`pallet-json-v1`, `bin-json-v1`, `process-event-v1`,
`technical-state-v1`). For untrusted or oversized inputs, refuse rather than
silently translate. Retained operation receipts, transaction records, logs and
consumed IDs grow with use; retention and migration need their own policy; offline backup is supported
but active restoration is not. P3 does not make an external database, actuator or physical action
atomic with the local consume operation; external adapters must implement
reconciliation in their own system. No industrial or exactly-once physical
execution guarantee is claimed.

## Reference validation

`python3 -B -m unittest -v tests.test_owner_lifecycle` exercises custom model
configurations, real TCP services, repeated feed/transfer/consume cycles,
owner authorization, atomic refusal, repeated-request replay after restarts, retained
identities, all four declared payload profiles, and independence of local
member IDs. A complete feed/plan/transfer/read/consume/replay cycle is also
exercised through external CLI invocations using private JSON request files.
`python3 -B verify.py` or `p3 verify` runs the full regression.

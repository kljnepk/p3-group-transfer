"""Owner-local inventory interface; no cross-model member assignments.

All mutating calls commit their receipt in the same SQLite transaction as the
local inventory changes. This interface is for cooperative model owners, not
an exactly-once protocol for external physical equipment.
"""
from __future__ import annotations

import json
from collections import Counter

import p3_runtime as rt
from p3_recovery import RecoveryModel

SCHEMA = "P3_OWNER_INVENTORY_1"
MAX_BATCH = 64


class OwnerModel(RecoveryModel):
    def _mutate(self, op, p):
        rt.fields(p, {"op_id", "items"})
        oid = rt.ident(p["op_id"])
        rt.require(type(p["items"]) is list and 1 <= len(p["items"]) <= MAX_BATCH,
                   "OWNER_BATCH_SIZE")
        request = rt.canonical(p)
        with rt.transaction(self.db):
            previous = self.db.execute("SELECT * FROM owner_operations WHERE op_id=?", (oid,)).fetchone()
            if previous is not None:
                rt.require(previous["operation"] == op and previous["request"] == request,
                           "OWNER_OP_ID_CONFLICT")
                return json.loads(previous["result"])
            if op == "owner.add":
                rt.require(self.role == "source", "SOURCE_ONLY")
                ids = self._add(p["items"])
            else:
                rt.require(self.role == "target", "TARGET_ONLY")
                ids = self._consume(oid, p["items"])
            result = {"schema": SCHEMA, "op_id": oid, "operation": op, "status": "COMMITTED",
                      "count": len(ids), "cargo_ids": ids, "request_digest": rt.digest(p)}
            self.db.execute("INSERT INTO owner_operations VALUES(?,?,?,?)",
                            (oid, op, request, rt.canonical(result)))
            self.event("OWNER_INVENTORY_COMMITTED", result)
            return result

    def _add(self, items):
        ids, increments, validated = set(), Counter(), []
        for item in items:
            rt.fields(item, {"member_id", "profile", "payload"})
            mid, prof = rt.ident(item["member_id"]), rt.profile(item["profile"])
            rt.check_bundle([item["payload"]], prof, 1)
            cid = item["payload"]["cargo_id"]
            rt.require(cid not in ids, "DUPLICATE_CARGO")
            ids.add(cid)
            rt.require(self.db.execute("SELECT 1 FROM items WHERE cargo_id=?", (cid,)).fetchone() is None,
                       "CARGO_ALREADY_PRESENT")
            e = self.db.execute("SELECT * FROM elements WHERE member_id=?", (mid,)).fetchone()
            rt.require(e is not None and e["enabled"] == 1 and e["profile"] == prof,
                       "OWNER_MEMBER_CONTRACT")
            increments[mid] += 1
            # OUTBOX still counts: it could be restored after a sealed abort.
            used = self.db.execute("SELECT COUNT(*) FROM items WHERE member_id=? AND state!='EXPORTED'",
                                   (mid,)).fetchone()[0]
            rt.require(used + increments[mid] <= e["capacity"], "OWNER_CAPACITY")
            validated.append((cid, mid, prof, rt.canonical(item["payload"])))
        self.db.executemany("INSERT INTO items VALUES(?,?,?,'AVAILABLE',NULL,?)", validated)
        return [v[0] for v in validated]

    def _consume(self, oid, items):
        seen, validated = set(), []
        for item in items:
            rt.fields(item, {"cargo_id", "payload_digest"})
            cid = rt.ident(item["cargo_id"])
            rt.require(cid not in seen, "DUPLICATE_CARGO")
            seen.add(cid)
            row = self.db.execute("SELECT * FROM items WHERE cargo_id=? AND state='AVAILABLE'", (cid,)).fetchone()
            rt.require(row is not None, "OWNER_ITEM_NOT_AVAILABLE")
            payload = json.loads(row["payload"])
            rt.require(item["payload_digest"] == rt.digest(payload), "OWNER_PAYLOAD_MISMATCH")
            delivery = self.txrow(row["txn_id"]) if row["txn_id"] is not None else None
            rt.require(delivery is not None and delivery["state"] == "DELIVERED", "OWNER_DELIVERY_REQUIRED")
            validated.append((cid, row["txn_id"], item["payload_digest"], oid))
        # Retain identity permanently; a different transaction cannot redeliver it.
        self.db.executemany("INSERT INTO owner_consumed VALUES(?,?,?,?)", validated)
        self.db.executemany("DELETE FROM items WHERE cargo_id=?", [(x[0],) for x in validated])
        return [x[0] for x in validated]

    def _list(self, p):
        rt.fields(p, set(), {"after", "limit"})
        after = rt.ident(p["after"]) if "after" in p else ""
        limit = rt.integer(p.get("limit", MAX_BATCH), 1, MAX_BATCH)
        rows = self.db.execute("SELECT * FROM items WHERE state='AVAILABLE' AND cargo_id>? "
                               "ORDER BY cargo_id LIMIT ?", (after, limit + 1)).fetchall()
        more = len(rows) > limit
        result = []
        for row in rows[:limit]:
            payload = json.loads(row["payload"])
            result.append({"cargo_id": row["cargo_id"], "member_id": row["member_id"],
                           "profile": row["profile"], "payload": payload,
                           "payload_digest": rt.digest(payload), "txn_id": row["txn_id"]})
        return {"schema": SCHEMA, "items": result, "next_after": result[-1]["cargo_id"] if more else None}

    def dispatch(self, op, p, admin):
        if op in {"owner.add", "owner.consume", "owner.list", "owner.receipt"}:
            rt.require(admin, "ADMIN_REQUIRED")
            if op == "owner.list":
                return self._list(p)
            if op == "owner.receipt":
                rt.fields(p, {"op_id"})
                oid = rt.ident(p["op_id"])
                row = self.db.execute("SELECT result FROM owner_operations WHERE op_id=?", (oid,)).fetchone()
                return {"schema": SCHEMA, "op_id": oid, "status": "NOT_FOUND"} if row is None else json.loads(row[0])
            return self._mutate(op, p)
        return super().dispatch(op, p, admin)

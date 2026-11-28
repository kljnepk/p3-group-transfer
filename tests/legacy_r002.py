"""Stdlib-only unit tests. No network sockets in these tests."""
from __future__ import annotations
import io
import json
from pathlib import Path
import unittest


def run_tests(root: Path, runtime) -> dict:
    root.mkdir(mode=0o700)
    rt = runtime

    class UnitTests(unittest.TestCase):
        def setUp(self):
            self.folder = root / self._testMethodName
            self.folder.mkdir(mode=0o700)
            self.stores = []

        def tearDown(self):
            for store in reversed(self.stores):
                try:
                    store.close()
                except Exception:
                    pass

        def refuse(self, code, fn, *args, **kwargs):
            with self.assertRaises(rt.Refusal) as got:
                fn(*args, **kwargs)
            self.assertEqual(got.exception.code, code)

        def offer(self, role, members=4, available=12, prof="pallet-json-v1", generation=1):
            return {"model": "U_SOURCE" if role == "source" else "U_TARGET", "role": role,
                    "class_id": "buffer-port-" + role, "group_id": rt.group_key(role, prof),
                    "profile": prof, "members": members, "available": available, "generation": generation}

        def config(self, role="source", number=2):
            cfg = {"role": role, "model": "UNIT_" + role, "elements": [], "items": []}
            for i in range(number):
                mid = "UNIT_PRIVATE_" + role + "_" + str(i)
                cfg["elements"].append({"member_id": mid, "profile": "pallet-json-v1", "capacity": 3, "enabled": True})
                if role == "source":
                    for j in range(3):
                        cfg["items"].append({"member_id": mid, "profile": "pallet-json-v1",
                                             "payload": {"cargo_id": "UNIT_CARGO_" + str(i * 3 + j), "kind": "pallet", "units": 1}})
            return cfg

        def model(self, role="source", config=None):
            path = self.folder / (role + "_" + str(len(self.stores)))
            path.mkdir(mode=0o700)
            obj = rt.Model(path, config or self.config(role))
            self.stores.append(obj)
            return obj, path

        def args(self, role="source", txid="UNIT_TX", q=4, generation=1):
            return {"txn_id": txid, "relation_id": "rel_unit", "group_id": rt.group_key(role, "pallet-json-v1"),
                    "profile": "pallet-json-v1", "q": q, "generation": generation}

        def bundle(self, q=4):
            items = [{"cargo_id": "DELIVERY_" + str(i), "kind": "pallet", "units": 1} for i in range(q)]
            return {"txn_id": "UNIT_TX", "relation_id": "rel_unit", "status": "OUTBOX", "q": q,
                    "profile": "pallet-json-v1", "items": items, "digest": rt.digest(items)}

        def test_01_minimum_and_pair_count(self):
            plan = rt.plan_relation([self.offer("source", available=12)], [self.offer("target", available=16)], "pallet-json-v1", 7)
            self.assertEqual((plan["q"], plan["pair_count"]), (7, 16))
            self.assertEqual(rt.check_plan(plan), plan)

        def test_02_target_bottleneck(self):
            p = rt.plan_relation([self.offer("source")], [self.offer("target", available=2)], "pallet-json-v1", 7)
            self.assertEqual(p["q"], 2)

        def test_03_source_bottleneck(self):
            p = rt.plan_relation([self.offer("source", available=1)], [self.offer("target")], "pallet-json-v1", 7)
            self.assertEqual(p["q"], 1)

        def test_04_unique_pair_rejected(self):
            self.refuse("NO_SAFE_NONUNIQUE_GROUPS", rt.plan_relation, [self.offer("source", members=1)], [self.offer("target", members=1)], "pallet-json-v1", 1)

        def test_05_one_to_many_allowed(self):
            self.assertEqual(rt.plan_relation([self.offer("source", members=1)], [self.offer("target", members=2)], "pallet-json-v1", 1)["pair_count"], 2)

        def test_06_many_to_one_allowed(self):
            self.assertEqual(rt.plan_relation([self.offer("source", members=2)], [self.offer("target", members=1)], "pallet-json-v1", 1)["pair_count"], 2)

        def test_07_no_capacity_rejected(self):
            self.refuse("NO_CAPACITY", rt.plan_relation, [self.offer("source", available=0)], [self.offer("target")], "pallet-json-v1", 1)

        def test_08_empty_groups_rejected(self):
            self.refuse("NO_SAFE_NONUNIQUE_GROUPS", rt.plan_relation, [], [], "pallet-json-v1", 1)

        def test_09_incompatible_profiles_rejected(self):
            self.refuse("NO_SAFE_NONUNIQUE_GROUPS", rt.plan_relation, [self.offer("source")], [self.offer("target", prof="bin-json-v1")], "pallet-json-v1", 1)

        def test_10_boolean_not_integer(self):
            self.refuse("INVALID_INTEGER", rt.plan_relation, [self.offer("source")], [self.offer("target")], "pallet-json-v1", True)

        def test_11_zero_demand_rejected(self):
            self.refuse("INVALID_INTEGER", rt.plan_relation, [self.offer("source")], [self.offer("target")], "pallet-json-v1", 0)

        def test_12_unknown_profile_rejected(self):
            self.refuse("UNSUPPORTED_PROFILE", rt.profile, "undocumented-contract")

        def test_13_unknown_group_fields_rejected(self):
            offer = dict(self.offer("source"), members_from_partner=["FORBIDDEN"])
            self.refuse("INVALID_FIELDS", rt.check_group, offer, "source")

        def test_14_forged_plan_quantity_rejected(self):
            p = rt.plan_relation([self.offer("source")], [self.offer("target")], "pallet-json-v1", 7)
            p["q"] = 8
            self.refuse("PLAN_MISMATCH", rt.check_plan, p)

        def test_15_forged_group_key_rejected(self):
            offer = dict(self.offer("source"), group_id="forged")
            self.refuse("INVALID_GROUP_KEY", rt.check_group, offer, "source")

        def test_16_duplicate_json_key_rejected(self):
            self.refuse("DUPLICATE_JSON_KEY", rt.strict_loads, '{"q":1,"q":2}')

        def test_17_nonfinite_json_rejected(self):
            self.refuse("NONFINITE_JSON", rt.strict_loads, '{"q":NaN}')

        def test_18_invalid_json_rejected(self):
            self.refuse("INVALID_JSON", rt.strict_loads, b'not-json')

        def test_19_prepare_reserves_without_generation_change(self):
            m, _ = self.model()
            m.prepare(self.args())
            self.assertEqual(m.generation, 1)
            self.assertEqual(m.offers()[0]["available"], 2)

        def test_20_prepare_is_idempotent(self):
            m, _ = self.model()
            p = self.args()
            self.assertEqual(m.prepare(p), m.prepare(p))
            self.assertEqual(m.offers()[0]["available"], 2)

        def test_21_transaction_identity_conflict(self):
            m, _ = self.model()
            m.prepare(self.args())
            self.refuse("TX_ID_CONFLICT", m.prepare, self.args(q=3))

        def test_22_reservation_overflow_rolls_back(self):
            m, _ = self.model()
            m.prepare(self.args(q=5))
            self.refuse("INSUFFICIENT_CAPACITY", m.prepare, self.args(txid="OTHER", q=4))
            self.assertEqual(m.offers()[0]["available"], 1)
            self.assertIsNone(m.txrow("OTHER"))

        def test_23_stale_generation_rejected(self):
            m, _ = self.model()
            self.refuse("STALE_GENERATION", m.prepare, self.args(generation=2))
            self.assertEqual(m.offers()[0]["available"], 6)

        def test_24_target_reserves_capacity(self):
            m, _ = self.model("target")
            m.prepare(self.args("target"))
            self.assertEqual(m.offers()[0]["available"], 2)
            self.assertEqual(m.generation, 1)

        def test_25_abort_releases(self):
            m, _ = self.model()
            m.prepare(self.args())
            m.abort("UNIT_TX")
            self.assertEqual(m.offers()[0]["available"], 6)
            self.assertEqual(m.abort("UNIT_TX")["status"], "ABORTED")

        def test_26_no_export_without_reservation(self):
            m, _ = self.model()
            self.refuse("UNKNOWN_TRANSACTION", m.export, "UNIT_TX")

        def test_27_export_is_idempotent(self):
            m, _ = self.model()
            m.prepare(self.args())
            first = m.export("UNIT_TX")
            self.assertEqual(first, m.export("UNIT_TX"))
            self.assertEqual(m.public_state()["counts"].get("OUTBOX"), 4)

        def test_28_outbox_cannot_be_aborted(self):
            m, _ = self.model()
            m.prepare(self.args()); m.export("UNIT_TX")
            self.refuse("ALREADY_EXPORTED_OR_DELIVERED", m.abort, "UNIT_TX")

        def test_29_target_delivery_and_duplicate(self):
            m, _ = self.model("target")
            m.prepare(self.args("target"))
            bundle = self.bundle()
            first = m.deliver("UNIT_TX", bundle)
            self.assertEqual(first, m.deliver("UNIT_TX", bundle))
            self.assertEqual(m.public_state()["counts"].get("AVAILABLE"), 4)

        def test_30_duplicate_cargo_in_bundle_rejected(self):
            m, _ = self.model("target")
            m.prepare(self.args("target"))
            bundle = self.bundle(); bundle["items"][1] = dict(bundle["items"][0])
            bundle["digest"] = rt.digest(bundle["items"])
            self.refuse("DUPLICATE_CARGO", m.deliver, "UNIT_TX", bundle)
            self.assertFalse(m.public_state()["counts"])

        def test_31_wrong_cargo_profile_rejected(self):
            m, _ = self.model("target")
            m.prepare(self.args("target"))
            bundle = self.bundle(); bundle["items"][0]["kind"] = "bin"
            bundle["digest"] = rt.digest(bundle["items"])
            self.refuse("CARGO_PROFILE", m.deliver, "UNIT_TX", bundle)

        def test_32_finalize_then_replay(self):
            m, _ = self.model(); m.prepare(self.args())
            b = m.export("UNIT_TX")
            receipt = {key: b[key] for key in ("txn_id", "relation_id", "q", "digest")}
            receipt["status"] = "DELIVERED"
            first = m.finalize("UNIT_TX", receipt)
            self.assertEqual(first, m.finalize("UNIT_TX", receipt))
            self.assertEqual(b, m.export("UNIT_TX"))
            self.assertEqual(m.public_state()["counts"].get("EXPORTED"), 4)

        def test_33_false_receipt_rejected(self):
            m, _ = self.model(); m.prepare(self.args()); b = m.export("UNIT_TX")
            receipt = {key: b[key] for key in ("txn_id", "relation_id", "q", "digest")}
            receipt.update(status="DELIVERED", digest="0" * 64)
            self.refuse("RECEIPT_MISMATCH", m.finalize, "UNIT_TX", receipt)
            self.assertEqual(m.public_state()["counts"].get("OUTBOX"), 4)

        def test_34_technical_change_invalidates_prepared(self):
            m, _ = self.model("target"); m.prepare(self.args("target"))
            m.technical_free_capacity("pallet-json-v1", 2)
            self.assertEqual(m.generation, 2)
            self.refuse("RESERVATION_INVALID", m.check_prepared, "UNIT_TX")
            self.assertEqual(sum(g["available"] for g in m.offers()), 2)

        def test_35_rename_not_relation_change(self):
            m, _ = self.model()
            before = m.offers()
            m.rename()
            self.assertEqual(before, m.offers())
            self.assertTrue(all(r[0].startswith("RENAMED_PRIVATE_") for r in m.db.execute("SELECT member_id FROM items")))

        def test_36_restart_does_not_reseed(self):
            cfg = self.config(); m, path = self.model(config=cfg)
            m.prepare(self.args()); b = m.export("UNIT_TX"); m.close(); self.stores.remove(m)
            n = rt.Model(path, cfg); self.stores.append(n)
            self.assertEqual(n.export("UNIT_TX"), b)
            self.assertEqual(n.public_state()["counts"].get("OUTBOX"), 4)

        def test_37_disabled_member_excluded(self):
            cfg = self.config("target"); cfg["elements"][1]["enabled"] = False
            m, _ = self.model("target", cfg)
            self.assertEqual((m.offers()[0]["members"], m.offers()[0]["available"]), (1, 3))

        def test_38_nonloopback_client_forbidden(self):
            self.refuse("NON_LOOPBACK_FORBIDDEN", rt.rpc, {"host": "192.0.2.1"}, "state", {})

        def test_39_prepare_partner_member_field_rejected(self):
            m, _ = self.model()
            p = dict(self.args(), partner_member_id="FORBIDDEN")
            self.refuse("INVALID_FIELDS", m.prepare, p)

        def test_40_terminal_replay_precedes_generation_check(self):
            m, _ = self.model("target"); m.prepare(self.args("target")); b = self.bundle()
            first = m.deliver("UNIT_TX", b)
            m.technical_free_capacity("pallet-json-v1", 1)
            self.assertEqual(m.generation, 2)
            self.assertEqual(m.deliver("UNIT_TX", b), first)

    out = io.StringIO()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(UnitTests)
    result = unittest.TextTestRunner(stream=out, verbosity=2).run(suite)
    (root / "UNIT_TESTS.txt").write_text(out.getvalue(), encoding="utf-8")
    summary = {"status": "PASS" if result.wasSuccessful() else "FAIL", "tests_run": result.testsRun,
               "failures": len(result.failures), "errors": len(result.errors), "skipped": len(result.skipped),
               "network_used": False}
    (root / "UNIT_TESTS.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary

import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import compare
import demo
from p3_cluster import Cluster
import p3_runtime as rt
import p3_topology as topo


ROOT = Path(__file__).resolve().parents[1]
PROFILE = "pallet-json-v1"


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cluster(self, source=None, target=None):
        return self.enterContext(Cluster(self.root / "run", source or demo.model("source"), target or demo.model("target")))

    def db(self, role):
        name = "coordinator.sqlite3" if role == "coordinator" else "model.sqlite3"
        conn = sqlite3.connect((self.root / "run" / role / name).as_uri() + "?mode=ro", uri=True)
        self.addCleanup(conn.close)
        return conn

    def assertRefusal(self, expected, fn, *args, **kwargs):
        with self.assertRaises(rt.Refusal) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, expected)

    def test_filing_example_and_evidence(self):
        actual = demo.example(self.root / "run")
        self.assertEqual(actual, json.loads((ROOT / "evidence" / "example.json").read_text()))
        for role, expected in (("source", [3, 3, 1]), ("target", [4, 3])):
            row = self.db(role).execute("SELECT allocation FROM tx WHERE txn_id='T1'").fetchone()
            self.assertEqual([p["quantity"] for p in json.loads(row[0])], expected)

    def test_anchor_distances_and_degree_are_derived(self):
        cfg = demo.model("source")
        graph = cfg["topology"]
        members = list(graph["channels"])
        initial = topo.compile_graph(graph, members)
        self.assertEqual(len({cls for cls, _ in initial.values()}), 1)
        self.assertEqual(initial[members[0]][1], {"type":"transfer_port", "distance":[1,1], "degree":2})
        graph["edges"].remove([graph["anchors"][0], members[0]])
        split = topo.compile_graph(graph, members)
        self.assertEqual(split[members[0]][1]["distance"], [3, 1])
        self.assertEqual(split[members[0]][1]["degree"], 1)
        self.assertNotEqual(split[members[0]][0], split[members[1]][0])
        graph["nodes"][members[1]] = "lift_port"
        changed = topo.compile_graph(graph, members)
        self.assertNotEqual(changed[members[1]][0], split[members[1]][0])

    def test_topology_split_limits_real_allocation(self):
        src = demo.model("source")
        ids = list(src["topology"]["channels"])
        src["topology"]["edges"].remove([src["topology"]["anchors"][0], ids[0]])
        cl = self.cluster(src)
        self.assertEqual(sorted(o["members"] for o in cl.state("source")["offers"]), [1, 3])
        plan = cl.plan(12)
        self.assertEqual((plan["source"]["members"], plan["q"]), (3, 9))
        self.assertEqual(cl.transfer("SPLIT", plan)["status"], "DONE")
        used = json.loads(self.db("source").execute("SELECT allocation FROM tx WHERE txn_id='SPLIT'").fetchone()[0])
        self.assertEqual({r["member_id"] for r in used}, set(ids[1:]))

    def test_topology_change_invalidates_prepared_and_survives_restart(self):
        cfg = demo.model("source")
        cl = self.cluster(cfg)
        old = cl.plan(7)
        self.assertEqual(cl.transfer("BEFORE", old, "READY")["stage"], "READY")
        self.assertEqual(cl.state("source")["generation"], 1)
        graph = cfg["topology"]
        graph["edges"].pop()
        self.assertEqual(cl.call("source", "lab.replace_topology", {"topology": graph}, admin=True)["generation"], 2)
        self.assertEqual(cl.state("source")["counts"]["AVAILABLE"], 12)
        self.assertEqual(cl.call("coordinator", "resume", {"txn_id":"BEFORE"})["status"], "ABORTED")
        cl.restart_all()
        self.assertEqual(cl.state("source")["generation"], 2)
        self.assertEqual(sorted(o["members"] for o in cl.state("source")["offers"]), [1, 3])
        self.assertEqual(cl.transfer("STALE", old)["reason"], "STALE_GENERATION")
        self.assertEqual(cl.transfer("AFTER", cl.plan(12))["q"], 9)

    def test_renaming_ports_preserves_group_identity(self):
        cl = self.cluster()
        plan = cl.plan(4)
        for role in ("source", "target"):
            self.assertEqual(cl.call(role, "lab.rename_members", {}, admin=True)["generation"], 1)
        self.assertEqual(cl.plan(4), plan)
        cl.restart_all()
        self.assertEqual(cl.transfer("RENAMED", plan)["status"], "DONE")
        for role in ("source", "target"):
            allocation = self.db(role).execute("SELECT allocation FROM tx").fetchone()[0]
            self.assertIn("RENAMED_PRIVATE_", allocation)
        wire = (self.root / "run" / "coordinator" / "wire.jsonl").read_text()
        self.assertNotIn("RENAMED_PRIVATE_", wire)
        self.assertNotIn("PRIVATE_MEMBER_", wire)

    def test_cycle_narrows_the_group_before_execution(self):
        src = demo.model("source", 3, channels=[["X"], ["Y"], ["Z"]])
        dst = demo.model("target", 3, channels=[["X","Z"], ["X","Y"], ["Y","Z"]])
        cl = self.cluster(src, dst)
        plan = cl.plan(7)
        self.assertEqual((plan["pair_count"], plan["q"]), (2, 4))
        self.assertEqual(cl.transfer("CYCLE", plan)["status"], "DONE")
        sets = []
        for role, cfg in (("source", src), ("target", dst)):
            allocations = json.loads(self.db(role).execute("SELECT allocation FROM tx").fetchone()[0])
            sets.append([set(cfg["topology"]["channels"][x["member_id"]]) for x in allocations])
        self.assertTrue(all(a & b for a in sets[0] for b in sets[1]))
        expected = json.loads((ROOT / "evidence" / "cycle.json").read_text())
        self.assertEqual(expected["delivered"], plan["q"])
        matrix = [[bool(set(a) & set(b)) for b in dst["topology"]["channels"].values()]
                  for a in src["topology"]["channels"].values()]
        self.assertEqual(expected["compatible"], matrix)
        for role, cfg in (("source", src), ("target", dst)):
            chosen = [i for i, m in enumerate(cfg["topology"]["channels"].values(), 1)
                      if sorted(m) in plan[role]["masks"]]
            self.assertEqual(expected[role + "_ports"], chosen)

    def test_unequal_groups_with_no_universal_single_label(self):
        cl = self.cluster(demo.model("source", 1, channels=[["X","Y"]]),
                          demo.model("target", 2, channels=[["X"],["Y"]]))
        plan = cl.plan(3)
        self.assertEqual([plan[r]["members"] for r in ("source", "target")], [1, 2])
        self.assertEqual(cl.transfer("MIXED", plan)["q"], 3)

    def test_no_safe_group_has_no_transaction_effect(self):
        cl = self.cluster(demo.model("source", 2, channels=[["X"],["Y"]]),
                          demo.model("target", 2, channels=[["X"],["Y"]]))
        self.assertRefusal("NO_SAFE_NONUNIQUE_GROUPS", cl.plan, 6)
        for role in ("source", "target", "coordinator"):
            self.assertEqual(self.db(role).execute("SELECT count(*) FROM tx").fetchone()[0], 0)

    def test_one_pair_and_disconnected_or_ineligible_ports(self):
        src = demo.model("source", 3)
        keys = list(src["topology"]["channels"])
        src["topology"]["edges"] = [e for e in src["topology"]["edges"] if keys[1] not in e]
        src["elements"][2]["enabled"] = False
        src["items"] = [i for i in src["items"] if i["member_id"] != keys[2]]
        cl = self.cluster(src, demo.model("target", 1))
        self.assertEqual(cl.state("source")["offers"][0]["members"], 1)
        self.assertRefusal("NO_SAFE_NONUNIQUE_GROUPS", cl.plan, 3)

    def test_overlapping_reservations_count_each_slot_once(self):
        cl = self.cluster(demo.model("source", 4, channels=[["X","Y"]]*4),
                          demo.model("target", 2, channels=[["X","Y"]]*2))
        plan = cl.plan(7)
        self.assertEqual(cl.transfer("HELD", plan, "READY")["stage"], "READY")
        self.assertEqual(cl.plan(6)["q"], 1)
        self.assertEqual(cl.transfer("TOO_BIG", plan)["status"], "ABORTED")
        self.assertEqual(cl.state("target")["generation"], 1)
        self.assertEqual(cl.call("coordinator", "resume", {"txn_id":"HELD"})["q"], 7)
        self.assertEqual(cl.transfer("LAST", cl.plan(4))["q"], 1)

    def test_sealed_abort_across_distinct_local_generations(self):
        cl = self.cluster()
        cl.call("target", "lab.set_free_capacity", {"profile":PROFILE, "free":10}, admin=True)
        plan = cl.plan(4)
        self.assertEqual([plan[r]["generation"] for r in ("source", "target")], [1, 2])
        self.assertEqual(cl.transfer("INTERRUPTED", plan, "OUTBOX")["stage"], "OUTBOX")
        bundle = cl.call("source", "export", {"txn_id":"INTERRUPTED"})
        cl.call("target", "lab.set_free_capacity", {"profile":PROFILE, "free":2}, admin=True)
        cl.restart_all()
        result = cl.call("coordinator", "recover", {"txn_id":"INTERRUPTED"})
        self.assertEqual(result["status"], "ABORTED_RECOVERED")
        self.assertEqual(cl.call("coordinator", "recover", {"txn_id":"INTERRUPTED"}), result)
        self.assertRefusal("RESERVATION_INVALID", cl.call, "target", "deliver", {"txn_id":"INTERRUPTED", "bundle":bundle})
        self.assertEqual(cl.state("source")["counts"], {"AVAILABLE":12})
        self.assertEqual(cl.state("target")["counts"], {})

    def test_delivered_payload_survives_lost_ack_and_restart(self):
        cl = self.cluster()
        plan = cl.plan(4)
        cl.transfer("LOST_ACK", plan, "OUTBOX")
        bundle = cl.call("source", "export", {"txn_id":"LOST_ACK"})
        cl.call("target", "deliver", {"txn_id":"LOST_ACK", "bundle":bundle})  # Coordinator never receives this reply.
        cl.restart_all()
        recovered = cl.call("coordinator", "recover", {"txn_id":"LOST_ACK"})
        self.assertEqual(recovered["status"], "DONE")
        self.assertEqual(cl.transfer("LOST_ACK", plan), recovered)
        self.assertEqual(cl.state("target")["counts"], {"AVAILABLE":4})
        count = self.db("target").execute("SELECT count(*) FROM events WHERE event='DELIVERED'").fetchone()[0]
        self.assertEqual(count, 1)

    def test_profile_narrowing_and_typed_representations(self):
        profiles = ["pallet-json-v1", "process-event-v1","technical-state-v1","bin-json-v1"]
        src, dst = demo.model("source", profiles=profiles), demo.model("target", 8, profiles=profiles*2)
        cl = self.cluster(src, dst)
        for index, profile in enumerate(profiles):
            plan = cl.plan(3, profile)
            self.assertEqual(plan["pair_count"], 2)
            self.assertEqual(cl.transfer("TYPE_" + str(index), plan)["status"], "DONE")
        payloads = [json.loads(r[0]) for r in self.db("target").execute("SELECT payload FROM items ORDER BY cargo_id")]
        self.assertEqual(payloads, [i["payload"] for i in src["items"]])

    def test_rejects_invalid_graph_and_preserves_existing_revision(self):
        cfg = demo.model("source")
        cl = self.cluster(cfg)
        orig = cl.plan(3)
        for edit, error in (("anchor", "GRAPH_ANCHORS"), ("edge", "GRAPH_EDGE"), ("ports", "GRAPH_PORTS")):
            g = copy.deepcopy(cfg["topology"])
            if edit == "anchor":
                g["anchors"] *= 2
            elif edit == "edge":
                g["edges"].append(g["edges"][0][::-1])
            else:
                g["channels"].popitem()
            self.assertRefusal(error, cl.call, "source", "lab.replace_topology", {"topology":g}, admin=True)
        self.assertEqual(cl.plan(3), orig)

    def test_reordering_undirected_graph_keeps_live_reservation(self):
        src = demo.model("source", 4, channels=[["X", "Y"]]*4)
        cl = self.cluster(src)
        # Change the receiver's certified contract to match these source channels.
        target = demo.model("target", 4, channels=[["Y", "X"]]*4)
        cl.call("target", "lab.replace_topology", {"topology":target["topology"]}, admin=True)
        plan = cl.plan(5)
        self.assertEqual(cl.transfer("REORDER", plan, "READY")["stage"], "READY")
        graph = copy.deepcopy(src["topology"])
        graph["edges"] = [e[::-1] for e in reversed(graph["edges"])]
        graph["channels"] = {k:list(reversed(v)) for k,v in graph["channels"].items()}
        self.assertEqual(cl.call("source", "lab.replace_topology", {"topology":graph}, admin=True)["generation"], 1)
        self.assertEqual(cl.call("coordinator", "resume", {"txn_id":"REORDER"})["q"], 5)

    def test_lost_abort_seal_reply_and_late_delivery(self):
        cl = self.cluster()
        plan = cl.plan(4)
        cl.transfer("SEALED", plan, "OUTBOX")
        bundle = cl.call("source", "export", {"txn_id":"SEALED"})
        # The receiver commits the seal. Its response is lost to the coordinator.
        cl.call("target", "r005.seal_no_delivery", {"txn_id":"SEALED", "bundle_digest":bundle["digest"]})
        self.assertEqual(cl.state("source")["counts"]["OUTBOX"], 4)
        cl.restart_all()
        result = cl.call("coordinator", "recover", {"txn_id":"SEALED"})
        self.assertEqual(result["status"], "ABORTED_RECOVERED")
        self.assertRefusal("RESERVATION_INVALID", cl.call, "target", "deliver", {"txn_id":"SEALED", "bundle":bundle})
        self.assertEqual(cl.state("source")["counts"].get("AVAILABLE"), 12)
        self.assertEqual(cl.state("target")["counts"], {})

    def test_exhaustive_decision_matrix_matches_stored_results(self):
        result = compare.run()
        recorded = json.loads((ROOT / "evidence" / "selection.json").read_text())
        self.assertEqual(json.loads(json.dumps(result)), recorded)
        self.assertEqual(result["equal_quantity_to_p3"]["arbitrary_safe_group"], 256)

    def test_large_mask_catalogue_uses_only_certified_blocks(self):
        labels = [["common", "L" + str(i)] for i in range(6)]
        cl = self.cluster(demo.model("source", 6, channels=labels), demo.model("target", 6, channels=labels))
        self.assertEqual(len(cl.state("source")["offers"]), 7)
        plan = cl.plan(18)
        self.assertEqual((plan["pair_count"], plan["q"]), (36,18))
        self.assertEqual(cl.transfer("LARGE", plan)["q"], 18)

"""A relation digest is not proof of issuance by the coordinating process."""
from pathlib import Path
import sqlite3
import tempfile
import unittest

import demo
import p3_runtime as rt
from p3_cluster import Cluster, make_config

PROFILE = "pallet-json-v1"


class IssuedRelationTests(unittest.TestCase):
    def root(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Path(temp.name) / "run"

    def assert_refusal(self, code, fn, *args):
        with self.assertRaises(rt.Refusal) as caught:
            fn(*args)
        self.assertEqual(caught.exception.code, code)

    def assert_no_transactions(self, root):
        for role in ("source", "target", "coordinator"):
            name = "coordinator.sqlite3" if role == "coordinator" else "model.sqlite3"
            with sqlite3.connect((root / role / name).as_uri() + "?mode=ro", uri=True) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM tx").fetchone()[0], 0)

    def forged(self, cl, role):
        a, b = [cl.state(r)["offers"][0] for r in ("source", "target")]
        self.assertEqual((a["members"], b["members"]), (1, 1))
        if role == "source":
            a = dict(a, members=2)
        else:
            b = dict(b, members=2)
        plan = rt.plan_relation([a], [b], PROFILE, 1)
        self.assertEqual(plan["pair_count"], 2)
        self.assertEqual(rt.check_plan(plan), plan)
        return plan

    def test_single_pair_topology_cannot_be_fabricated(self):
        root = self.root()
        with Cluster(root, demo.model("source", 1), demo.model("target", 1)) as cl:
            self.assert_refusal("NO_SAFE_NONUNIQUE_GROUPS", cl.plan, 1)
            before = [cl.state(r)["counts"] for r in ("source", "target")]
            for role in ("source", "target"):
                self.assert_refusal("RELATION_NOT_ISSUED", cl.transfer, "FAKE_" + role, self.forged(cl, role))
            self.assert_no_transactions(root)
            self.assertEqual([cl.state(r)["counts"] for r in ("source", "target")], before)

    def test_single_pair_functional_cannot_be_fabricated(self):
        root = self.root()
        with Cluster(root, make_config("source", number=1), make_config("target", number=1)) as cl:
            self.assert_refusal("NO_SAFE_NONUNIQUE_GROUPS", cl.plan, 1)
            self.assert_refusal("RELATION_NOT_ISSUED", cl.transfer, "FAKE", self.forged(cl, "source"))
            self.assert_no_transactions(root)

    def test_changed_metadata_rejected_even_when_group_is_real(self):
        root = self.root()
        with Cluster(root, demo.model("source", 2), demo.model("target", 2)) as cl:
            issued = cl.plan(1)
            a = dict(issued["source"], members=issued["source"]["members"] + 1)
            altered = rt.plan_relation([a], [issued["target"]], PROFILE, 1)
            self.assertNotEqual(altered["relation_id"], issued["relation_id"])
            self.assert_refusal("RELATION_NOT_ISSUED", cl.transfer, "FAKE", altered)
            self.assert_no_transactions(root)
            self.assertEqual(cl.transfer("VALID", issued)["status"], "DONE")

    def test_issued_record_survives_restart_and_retry(self):
        root = self.root()
        with Cluster(root, demo.model("source", 2), demo.model("target", 2)) as cl:
            issued = cl.plan(2)
            cl.restart_all()
            self.assertEqual(cl.transfer("VALID", issued, "OUTBOX")["stage"], "OUTBOX")
            cl.restart_all()
            result = cl.transfer("VALID", issued)
            self.assertEqual((result["status"], result["q"]), ("DONE", 2))
            self.assertEqual(cl.transfer("VALID", issued), result)
            self.assertEqual(cl.state("target")["counts"]["AVAILABLE"], 2)
            other = rt.plan_relation([dict(issued["source"], members=3)], [issued["target"]], PROFILE, 1)
            self.assert_refusal("RELATION_NOT_ISSUED", cl.transfer, "FORGED_AFTER_RESTART", other)
            self.assertEqual(cl.state("target")["counts"]["AVAILABLE"], 2)

    def test_issued_stale_record_still_follows_revision_refusal(self):
        root = self.root()
        src = demo.model("source", 2)
        with Cluster(root, src, demo.model("target", 2)) as cl:
            issued = cl.plan(1)
            graph = src["topology"]
            graph["edges"].pop()
            cl.call("source", "lab.replace_topology", {"topology": graph}, admin=True)
            result = cl.transfer("STALE", issued)
            self.assertEqual((result["status"], result["reason"]), ("ABORTED", "STALE_GENERATION"))
            self.assertEqual(cl.state("target")["counts"].get("AVAILABLE", 0), 0)

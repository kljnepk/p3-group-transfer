"""Recover a proven pre-export invalidation without treating silence as proof."""
import copy
from pathlib import Path
import tempfile
import unittest

import demo
import p3_runtime as rt
from p3_cluster import Cluster
from p3_recovery import RecoveryCoordinator

PROFILE = "pallet-json-v1"


class PreExportRecoveryTests(unittest.TestCase):
    def scenario(self, lost_abort_role=None, lost_export_reply=False):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        cfg = demo.model("source", 2)
        cl = self.enterContext(Cluster(root / "models", cfg, demo.model("target", 2)))
        folder = root / "coordinator"
        folder.mkdir()
        state = {"injected": False, "lost_abort": False}

        def remote(role, op, args):
            if role == "source" and op == "export" and not state["injected"]:
                state["injected"] = True
                if lost_export_reply:
                    cl.call(role, op, args)
                graph = copy.deepcopy(cfg["topology"])
                graph["edges"].pop()
                cl.call("source", "lab.replace_topology", {"topology": graph}, admin=True)
                if lost_export_reply:
                    raise OSError("injected lost export reply")
            answer = cl.call(role, op, args)
            if role == lost_abort_role and op == "abort" and not state["lost_abort"]:
                state["lost_abort"] = True
                raise OSError("injected lost abort reply")
            return answer

        peers = {role: {"model_id": cl.active[role]["endpoint"]["model_id"]}
                 for role in ("source", "target")}

        def coordinator():
            co = RecoveryCoordinator(folder, peers, remote)
            self.addCleanup(co.close)
            return co

        return cl, coordinator

    def observe(self, cl, role):
        return cl.call(role, "r005.observe_tx", {"txn_id": "RACE"})

    def assert_restored(self, cl, co, plan):
        result = co.recover("RACE")
        self.assertEqual((result["status"], result["reason"]),
                         ("ABORTED", "SOURCE_INVALIDATED_BEFORE_EXPORT"))
        self.assertEqual(co.recover("RACE"), result)
        self.assertEqual(co.begin("RACE", plan, None), result)
        for role in ("source", "target"):
            self.assertEqual(self.observe(cl, role)["state"], "ABORTED")
        self.assertEqual(cl.state("source")["counts"], {"AVAILABLE": 6})
        self.assertEqual(cl.state("target")["counts"], {})
        self.assertEqual(sum(o["available"] for o in cl.state("target")["offers"]), 8)
        with self.assertRaises(rt.Refusal):
            cl.call("source", "export", {"txn_id": "RACE"})
        fresh = co.plan(PROFILE, 4)
        self.assertEqual(co.begin("FRESH", fresh, None)["status"], "DONE")
        self.assertEqual(cl.state("target")["counts"]["AVAILABLE"], fresh["q"])

    def test_invalidation_between_check_and_export_releases_reservation(self):
        cl, factory = self.scenario()
        co = factory()
        plan = co.plan(PROFILE, 4)
        self.assertEqual(co.begin("RACE", plan, None)["stage"], "BLOCKED")
        self.assertEqual(self.observe(cl, "source")["state"], "INVALIDATED")
        self.assertEqual(self.observe(cl, "target")["state"], "PREPARED")
        self.assertEqual(sum(o["available"] for o in cl.state("target")["offers"]), 4)
        self.assert_restored(cl, co, plan)

    def test_lost_source_abort_ack_and_restart(self):
        cl, factory = self.scenario(lost_abort_role="source")
        co = factory()
        plan = co.plan(PROFILE, 4)
        self.assertEqual(co.begin("RACE", plan, None)["stage"], "BLOCKED")
        self.assertEqual(co.recover("RACE")["status"], "PENDING")
        self.assertEqual(co.row("RACE")["stage"], "ABORTING")
        self.assertEqual(self.observe(cl, "source")["state"], "ABORTED")
        self.assertEqual(self.observe(cl, "target")["state"], "PREPARED")
        co.close()
        cl.restart_all()
        self.assert_restored(cl, factory(), plan)

    def test_lost_target_abort_ack_and_restart(self):
        cl, factory = self.scenario(lost_abort_role="target")
        co = factory()
        plan = co.plan(PROFILE, 4)
        self.assertEqual(co.begin("RACE", plan, None)["stage"], "BLOCKED")
        self.assertEqual(co.recover("RACE")["status"], "PENDING")
        self.assertEqual(co.row("RACE")["stage"], "ABORTING")
        self.assertEqual(self.observe(cl, "source")["state"], "ABORTED")
        self.assertEqual(self.observe(cl, "target")["state"], "ABORTED")
        co.close()
        cl.restart_all()
        self.assert_restored(cl, factory(), plan)

    def test_lost_export_reply_does_not_enter_pre_export_abort(self):
        cl, factory = self.scenario(lost_export_reply=True)
        co = factory()
        plan = co.plan(PROFILE, 4)
        self.assertEqual(co.begin("RACE", plan, None)["stage"], "EXPORTING")
        self.assertEqual(self.observe(cl, "source")["state"], "OUTBOX")
        self.assertEqual(co.recover("RACE")["status"], "ABORTED_RECOVERED")
        self.assertEqual(cl.state("source")["counts"], {"AVAILABLE": 6})
        self.assertEqual(cl.state("target")["counts"], {})

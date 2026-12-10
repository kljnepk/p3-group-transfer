"""A durable cancellation must also fence a preparation arriving later."""
import copy
from pathlib import Path
import tempfile
import unittest

import demo
import p3_runtime as rt
from p3_cluster import Cluster
from p3_recovery import RecoveryCoordinator

PROFILE = "pallet-json-v1"


def delayed_target_case(root, *, lost_abort=False, false_ack=False):
    cfg = demo.model("source", 2)
    with Cluster(root / "models", cfg, demo.model("target", 2)) as cl:
        folder = root / "coordinator"
        folder.mkdir()
        delayed = []
        fault = {"abort": lost_abort, "false_ack": false_ack}

        def remote(role, op, args):
            if role == "target" and op == "prepare" and not delayed:
                delayed.append(copy.deepcopy(args))
                raise OSError("injected delayed request")
            if role == "target" and op == "abort" and fault["false_ack"]:
                fault["false_ack"] = False
                return {"txn_id": args["txn_id"], "status": "NOT_FOUND"}
            answer = cl.call(role, op, args)
            if role == "target" and op == "abort" and fault["abort"]:
                fault["abort"] = False
                raise OSError("injected lost abort reply")
            return answer

        peers = {role: {"model_id": cl.active[role]["endpoint"]["model_id"]}
                 for role in ("source", "target")}
        co = RecoveryCoordinator(folder, peers, remote)
        try:
            plan = co.plan(PROFILE, 4)
            first = co.begin("DELAY", plan, None)
            assert first["status"] == "PENDING" and first["stage"] == "PREPARING", first
            assert not cl.call("target", "r005.observe_tx", {"txn_id": "DELAY"})["exists"]
            graph = copy.deepcopy(cfg["topology"])
            graph["edges"].pop()
            cl.call("source", "lab.replace_topology", {"topology": graph}, admin=True)
            aborted = co.advance("DELAY")
            co.close()
            cl.restart_all()
            co = RecoveryCoordinator(folder, peers, remote)
            recovered = co.recover("DELAY")
            free_before = sum(o["available"] for o in cl.state("target")["offers"])
            try:
                late = cl.call("target", "prepare", delayed[0])
            except rt.Refusal as exc:
                late = {"refusal": exc.code}
            free_after = sum(o["available"] for o in cl.state("target")["offers"])
            return {"first": first, "aborted": aborted, "recovered": recovered,
                    "late": late, "free_before": free_before, "free_after": free_after,
                    "stage": co.row("DELAY")["stage"],
                    "source_counts": cl.state("source")["counts"],
                    "target_counts": cl.state("target")["counts"]}
        finally:
            co.close()


class AbortFenceTests(unittest.TestCase):
    def run_case(self, **kw):
        with tempfile.TemporaryDirectory() as folder:
            return delayed_target_case(Path(folder), **kw)

    def assert_fenced(self, result):
        self.assertEqual(result["recovered"]["status"], "ABORTED")
        self.assertEqual(result["stage"], "ABORTED")
        self.assertEqual(result["late"], {"refusal": "RESERVATION_INVALID"})
        self.assertEqual((result["free_before"], result["free_after"]), (8, 8))
        self.assertEqual(result["source_counts"], {"AVAILABLE": 6})
        self.assertEqual(result["target_counts"], {})

    def test_delayed_target_prepare_cannot_follow_terminal_abort(self):
        result = self.run_case()
        self.assertEqual(result["aborted"]["status"], "ABORTED")
        self.assert_fenced(result)

    def test_lost_unknown_abort_reply_replayed_after_restart(self):
        result = self.run_case(lost_abort=True)
        self.assertEqual(result["aborted"]["stage"], "ABORTING")
        self.assert_fenced(result)

    def test_not_found_is_not_terminal_abort_ack(self):
        result = self.run_case(false_ack=True)
        self.assertEqual(result["aborted"]["stage"], "ABORTING")
        self.assertEqual(result["aborted"]["reason"], "ABORT_ACK_MISMATCH")
        self.assert_fenced(result)

    def test_source_unknown_abort_fences_preparation_but_not_other_id(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "run"
            with Cluster(root, demo.model("source", 2), demo.model("target", 2)) as cl:
                plan = cl.plan(2)
                args = {"txn_id": "LATE", "relation_id": plan["relation_id"],
                        "group_id": plan["source"]["group_id"], "profile": PROFILE,
                        "q": plan["q"], "generation": plan["source"]["generation"],
                        "target_generation": plan["target"]["generation"]}
                ack = {"txn_id": "LATE", "status": "ABORTED"}
                self.assertEqual(cl.call("source", "abort", {"txn_id": "LATE"}), ack)
                cl.restart_all()
                self.assertEqual(cl.call("source", "abort", {"txn_id": "LATE"}), ack)
                with self.assertRaises(rt.Refusal) as exc:
                    cl.call("source", "prepare", args)
                self.assertEqual(exc.exception.code, "RESERVATION_INVALID")
                self.assertEqual(cl.state("source")["counts"], {"AVAILABLE": 6})
                self.assertEqual(cl.transfer("FRESH", plan)["status"], "DONE")

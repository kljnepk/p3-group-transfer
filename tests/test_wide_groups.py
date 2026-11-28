"""Regression cases for classes with more than five distinct compatibility masks."""
import itertools
from pathlib import Path
import tempfile
import unittest

import compare
import demo
from p3_cluster import Cluster
import p3_runtime as rt


PROFILE = "pallet-json-v1"
SIX = [[label] for label in "ABCDEF"]
TWO = [["A", "B"]]


class WideGroupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cluster(self, source, target):
        return self.enterContext(Cluster(self.root / "run", source, target))

    def test_source_group_survives_restart_and_replay(self):
        cl = self.cluster(demo.model("source", 6, channels=SIX), demo.model("target", 1, channels=TWO))
        plan = cl.plan(4)
        self.assertEqual((plan["q"], plan["pair_count"], plan["source"]["masks"]), (4, 2, [["A"], ["B"]]))
        cl.restart_all()
        self.assertEqual(cl.transfer("WIDE", plan, "DELIVERED")["stage"], "DELIVERED")
        cl.restart_all()
        result = cl.transfer("WIDE", plan)
        self.assertEqual((result["status"], result["q"]), ("DONE", 4))
        self.assertEqual(result, cl.transfer("WIDE", plan))
        self.assertEqual(len(set(demo.available(self.root / "run", "target"))), 4)
        self.assertNotIn("PRIVATE_MEMBER_", (self.root / "run" / "coordinator" / "wire.jsonl").read_text())

    def test_target_group_preserves_local_choice(self):
        cl = self.cluster(demo.model("source", 1, channels=TWO), demo.model("target", 6, channels=SIX))
        plan = cl.plan(4)
        self.assertEqual((plan["q"], plan["pair_count"], plan["target"]["masks"]), (3, 2, [["A"], ["B"]]))
        self.assertEqual(cl.transfer("REVERSE", plan)["q"], 3)
        self.assertEqual(len(demo.available(self.root / "run", "target")), 3)

    def test_extension_increases_a_positive_catalogue_batch(self):
        target = [["A", "B", "C"], ["C"]]
        cl = self.cluster(demo.model("source", 6, channels=SIX), demo.model("target", 2, channels=target))
        plan = cl.plan(4)
        self.assertEqual(plan["q"], compare.arbitrary_safe_group(SIX, target, 4))
        self.assertEqual(cl.transfer("LARGER", plan)["q"], 4)

    def test_changed_generation_refuses_existing_wide_plan(self):
        source = demo.model("source", 6, channels=SIX)
        cl = self.cluster(source, demo.model("target", 1, channels=TWO))
        plan = cl.plan(4)
        graph = source["topology"]
        member = source["elements"][1]["member_id"]
        graph["channels"][member] = ["NEW"]
        cl.call("source", "lab.replace_topology", {"topology": graph}, admin=True)
        self.assertEqual(cl.transfer("STALE", plan)["reason"], "STALE_GENERATION")
        with self.assertRaises(rt.Refusal) as e:
            cl.plan(4)
        self.assertEqual(e.exception.code, "NO_SAFE_NONUNIQUE_GROUPS")

    def test_source_classes_remain_separate(self):
        source = demo.model("source", 6, channels=SIX)
        member = source["elements"][0]["member_id"]
        source["topology"]["nodes"][member] = "other_type"
        cl = self.cluster(source, demo.model("target", 1, channels=TWO))
        with self.assertRaises(rt.Refusal) as e:
            cl.plan(4)
        self.assertEqual(e.exception.code, "NO_SAFE_NONUNIQUE_GROUPS")

    def test_exhausted_stock_is_distinct_from_incompatible_group(self):
        source = demo.model("source", 6, channels=SIX)
        source["items"] = []
        cl = self.cluster(source, demo.model("target", 1, channels=TWO))
        with self.assertRaises(rt.Refusal) as e:
            cl.plan(4)
        self.assertEqual(e.exception.code, "NO_CAPACITY")

    def test_all_64_peer_masks_match_member_oracle_in_both_directions(self):
        # Construct the released catalogue from genuine local models in every case.
        def offers(role, masks, number):
            folder = self.root / (role + str(number))
            folder.mkdir()
            m = rt.Model(folder, demo.model(role, len(masks), channels=masks))
            try:
                return m.offers()
            finally:
                m.close()

        fan = {r: offers(r, SIX, 100) for r in ("source", "target")}
        subsets = (list(x) for n in range(7) for x in itertools.combinations("ABCDEF", n))
        for index, subset in enumerate(subsets):
            for side in ("source", "target"):
                other = "target" if side == "source" else "source"
                pivot = offers(other, [subset], index)
                left, right = (fan[side], pivot) if side == "source" else (pivot, fan[side])
                layouts = (SIX, [subset]) if side == "source" else ([subset], SIX)
                with self.subTest(side=side, subset=subset):
                    expected = compare.arbitrary_safe_group(*layouts, demand=4)
                    if expected:
                        plan = rt.plan_relation(left, right, PROFILE, 4)
                        self.assertEqual(plan["q"], expected)
                        self.assertEqual(plan["pair_count"], len(subset))
                    else:
                        with self.assertRaises(rt.Refusal) as e:
                            rt.plan_relation(left, right, PROFILE, 4)
                        self.assertEqual(e.exception.code, "NO_SAFE_NONUNIQUE_GROUPS")

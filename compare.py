"""Exhaustive small comparison of selection policies on identical inputs."""
import itertools
import json
from collections import Counter
from pathlib import Path
import tempfile

import p3_runtime as rt
from demo import model


def compatible(left, right):
    return bool(set(left).intersection(right))


def arbitrary_safe_group(source, target, demand):
    """Exhaust all nonempty member subsets; no single shared channel is required."""
    best = 0
    for i in range(1, 1 << len(source)):
        a = [s for n, s in enumerate(source) if i & (1 << n)]
        for j in range(1, 1 << len(target)):
            b = [t for n, t in enumerate(target) if j & (1 << n)]
            if len(a) * len(b) >= 2 and all(compatible(s, t) for s in a for t in b):
                best = max(best, min(demand, len(a) * 3, len(b) * 4))
    return best


def dynamic_pairs(source, target, demand):
    """Classical maximum matching of individual cargo units to receiver slots."""
    units = [p for p in source for _ in range(3)]
    slots = [p for p in target for _ in range(4)]
    assignments = {}

    def place(unit, visited):
        for slot, labels in enumerate(slots):
            if slot in visited or not compatible(units[unit], labels):
                continue
            visited.add(slot)
            if slot not in assignments or place(assignments[slot], visited):
                assignments[slot] = unit
                return True
        return False

    for unit in range(len(units)):
        if len(assignments) == demand:
            break
        place(unit, set())
    return len(assignments)


def ordinary_pool(left, right, demand):
    """Same aggregate messages as P3; an ordinary pool can serve a singleton pair."""
    return max((min(demand, a["available"], b["available"]) for a in left for b in right
                if a["channel"] == b["channel"] and a["profile"] == b["profile"]), default=0)


def run():
    options = ((), ("X",), ("Y",), ("X", "Y"))
    layouts = list(itertools.product(options, repeat=2))
    demand = 6
    sources, targets = {}, {}
    with tempfile.TemporaryDirectory() as work:
        for idx, masks in enumerate(layouts):
            for role, offers in (("source", sources), ("target", targets)):
                offers[masks] = {}
                for mode in ("channel", "blocks"):
                    folder = Path(work) / (mode + role + str(idx))
                    folder.mkdir()
                    cfg = model(role, 2, channels=[list(a) for a in masks])
                    cfg["topology"]["grouping"] = mode
                    store = rt.Model(folder, cfg)
                    try:
                        offers[masks][mode] = store.offers()
                    finally:
                        store.close()

    served, sum_q, pairs = Counter(), Counter(), Counter()
    methods = ("p3", "p3_one_label", "ordinary_pool", "arbitrary_safe_group", "dynamic_pairs")
    rows = []
    for left, right in itertools.product(layouts, repeat=2):
        values = {}
        for mode, name in (("blocks", "p3"), ("channel", "p3_one_label")):
            a, b = sources[left][mode], targets[right][mode]
            try:
                plan = rt.plan_relation(a, b, "pallet-json-v1", demand)
            except rt.Refusal as exc:
                if exc.code != "NO_SAFE_NONUNIQUE_GROUPS":
                    raise
                values[name] = 0
                continue
            def selected(offer, layout):
                if mode == "channel":
                    return [m for m in layout if offer["channel"] in m]
                return [m for m in layout if list(m) in offer["masks"]]
            la, lb = selected(plan["source"], left), selected(plan["target"], right)
            if (len(la) * len(lb) != plan["pair_count"] or plan["pair_count"] < 2
                    or not all(compatible(s, t) for s in la for t in lb)
                    or plan["q"] != min(demand, 3 * len(la), 4 * len(lb))):
                raise AssertionError("Invalid selection")
            values[name] = plan["q"]
        values.update(ordinary_pool=ordinary_pool(sources[left]["channel"], targets[right]["channel"], demand),
                      arbitrary_safe_group=arbitrary_safe_group(left, right, demand),
                      dynamic_pairs=dynamic_pairs(left, right, demand))
        q = values["p3"]
        cert_q = max((min(3 * sum(k in m for m in left), 4 * sum(k in m for m in right), demand)
                      for k in ("X", "Y") if sum(k in m for m in left) * sum(k in m for m in right) >= 2),
                     default=0)
        if not (values["p3_one_label"] == cert_q and cert_q <= q == values["arbitrary_safe_group"]
                and cert_q <= values["ordinary_pool"] <= values["dynamic_pairs"] and q <= values["dynamic_pairs"]):
            raise AssertionError("Selection differs from the independent bound")
        for method, value in values.items():
            served[method] += value > 0
            sum_q[method] += value
            if method != "p3":
                pairs[method] += value == q
        rows.append({"source": left, "target": right, "quantity": values})
    return {"layouts": len(rows), "source_capacity_per_port": 3, "target_capacity_per_port": 4,
            "demand": demand, "accepted_layouts": dict(served), "sum_planned_units": dict(sum_q),
            "equal_quantity_to_p3": dict(pairs), "rows": rows}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))

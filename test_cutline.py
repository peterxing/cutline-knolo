"""A witness can be checked without trusting the interval algorithm."""
from itertools import product
import json
from pathlib import Path
import unittest

from cutline import Tree, solve, replay, timeline


def example():
    return json.loads(Path(__file__).with_name("case.json").read_text())


class Tests(unittest.TestCase):
    def test_story(self):
        r = timeline()
        self.assertEqual([v["verdict"] for v in r], ["OPEN", "YES", "CONFLICT", "NO"])
        self.assertEqual([v.get("range") for v in r], [[64, 122], [100, 112], None, [95, 98]])
        self.assertEqual((r[2]["node"], r[2]["floor"], r[2]["ceiling"]), ("tern", 100, 98))
        self.assertEqual(r[0]["trace"]["vendor:1"], "scope:wrong-measure")
        self.assertEqual(r[0]["trace"]["yesterday:1"], "clock:not-target-observation")
        self.assertEqual(r[0]["trace"]["jetty-count:1"], "overlap:included")
        self.assertEqual(r[3]["trace"]["south-count:1"], "revision:superseded")

    def test_no_hindsight(self):
        case = example()
        self.assertNotIn("south-count:2", timeline()[1]["trace"])
        case["reports"] = case["reports"][:4]
        self.assertEqual(replay(case, case["replays"][0]), timeline()[0])

    def test_input_order(self):
        case = example()
        case["reports"].reverse()
        self.assertEqual([replay(case, t) for t in case["replays"]], timeline())

    def test_revision_retracts_without_resurrecting_old_scope(self):
        for kind in ["withdrawn", "shipped"]:
            case = example()
            case["reports"] = case["reports"][:5]
            case["reports"].append(dict(case["reports"][-1], rev=2, kind=kind))
            self.assertEqual(replay(case, case["replays"][1])["range"], [64, 122])

    def test_independent_source_conflict(self):
        tree = Tree.parse({"x": 10})
        a = solve(tree, {"x":[(1, 3), (4, 5)]}, 8)
        self.assertEqual(a["verdict"], "CONFLICT")

    def test_reject_bad_inputs(self):
        case = example()
        for field, value in [("observed", "2032-04-02T12:00:00"), ("node","missing"),
                             ("bounds", [True, 1]), ("bounds", [5, 4]), ("rev", -1)]:
            bad = example()
            bad["reports"][2][field] = value
            with self.assertRaises(ValueError):
                replay(bad, case["replays"][0])
        with self.assertRaises(ValueError):
            Tree.parse({"root": {"north": {"dock": 4}, "south": {"dock": 6}}})
        with self.assertRaises(ValueError):
            replay(case, "2032-04-02T11:59:59Z")
        case["reports"].append(case["reports"][0])
        with self.assertRaises(ValueError):
            replay(case, case["replays"][0])

    def test_exhaustive_oracle(self):
        # Five nodes, six evidence choices each. No interval propagation in oracle.
        tree = Tree.parse({"world": {"pair": {"a": 2, "b": 2}, "c": 2}})
        nodes = ["a","b","c","pair","world"]
        choices = [None, (0, 0), (0, 1), (1, 1), (1, 2), (2, 6)]
        worlds = [(a,b,c,a+b,a+b+c) for a,b,c in product(range(3), repeat=3)]
        count = 0
        for inputs in product(choices, repeat=5):
            claims = {name:[v] for name,v in zip(nodes,inputs) if v is not None}
            possible = [w for w in worlds if all(not interval or interval[0] <= n <= interval[1]
                                                 for interval,n in zip(inputs,w))]
            totals = {w[-1] for w in possible}
            for k in range(8):
                count += 1
                result = solve(tree, claims, k)
                truth = {total >= k for total in totals}
                expected = ("CONFLICT" if not truth else "OPEN" if len(truth) == 2 else
                            "YES" if True in truth else "NO")
                self.assertEqual(result["verdict"], expected)
                if not possible:
                    self.assertNotIn("minimum", result)
                    continue
                self.assertEqual(result["range"], [min(totals), max(totals)])
                for label, total in zip(["minimum","maximum"], result["range"]):
                    a,b,c = [result[label][x] for x in nodes[:3]]
                    self.assertIn((a,b,c,a+b,total), possible)
        self.assertEqual(count, 62208)


if __name__ == "__main__":
    unittest.main(verbosity=2)

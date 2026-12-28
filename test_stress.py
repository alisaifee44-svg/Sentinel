import unittest
from engine import stress_plan, replay

class RecoveryTests(unittest.TestCase):
    def test_smallest_passing_pool(self):
        for index, expected in enumerate([6, 6, 11]):
            with self.subTest(index=index):
                plan = stress_plan(index)
                self.assertEqual(plan["minimum"], expected)
                rows = {(r["limit"], r["ms"]): r for r in plan["rows"]}
                self.assertEqual(plan["tests"], 3 * len(rows))
                for size in range(4, expected + 1):
                    row = rows[size, 80]
                    self.assertEqual(row["passed"], size == expected)
                    self.assertEqual([c["rps"] for c in row["checks"]], plan["loads"])
                    for c in row["checks"]:
                        self.assertEqual(c["count"], c["rps"] * 20)
                        self.assertEqual(c["passed"], c["failed"] * 100 < c["count"])
                    peak = row["checks"][-1]
                    run = replay(index, dict(limit=size, ms=80, rps=peak["rps"]))
                    self.assertEqual(run["failed"], peak["failed"])
                    self.assertEqual(run["pass"], peak["passed"])

    def test_surge_boundary(self):
        plan = stress_plan(2)
        self.assertEqual(plan["loads"], [80, 100, 120])
        failures = {r["limit"]: r["checks"][-1]["failed"] for r in plan["rows"]}
        self.assertEqual([failures[n] for n in (8,10,11)], [352,25,0])

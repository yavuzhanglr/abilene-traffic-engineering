import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import main  # noqa: E402


class AbileneOptimizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demands, cls.topology = main.load_inputs()

    def test_dataset_shape_and_demand_coverage(self):
        self.assertEqual(len(self.demands), 132)
        self.assertEqual(len(self.topology), 30)
        self.assertAlmostEqual(self.demands["demand_mbps"].sum(), 3915.294162, places=6)
        expected = {(s, t) for s in main.NODES for t in main.NODES if s != t}
        self.assertEqual(set(zip(self.demands.source, self.demands.target)), expected)

    def test_lp_improves_normal_snapshot_peak_utilization(self):
        ecmp, lp = main.solve_case(self.topology, self.demands, "unit-test")
        self.assertLess(lp.max_utilization, ecmp.max_utilization)
        self.assertAlmostEqual(ecmp.max_utilization * 100, 9.415932006, places=5)
        self.assertAlmostEqual(lp.max_utilization * 100, 5.719569677, places=5)

    def test_link_failure_classification(self):
        import networkx as nx
        bridge = self.topology[
            ~(((self.topology.source == "ATLAM5") & (self.topology.target == "ATLAng"))
              | ((self.topology.source == "ATLAng") & (self.topology.target == "ATLAM5")))
        ]
        self.assertFalse(nx.is_strongly_connected(main.build_graph(bridge)))
        non_bridge = self.topology[
            ~(((self.topology.source == "NYCMng") & (self.topology.target == "WASHng"))
              | ((self.topology.source == "WASHng") & (self.topology.target == "NYCMng")))
        ]
        self.assertTrue(nx.is_strongly_connected(main.build_graph(non_bridge)))


if __name__ == "__main__":
    unittest.main()

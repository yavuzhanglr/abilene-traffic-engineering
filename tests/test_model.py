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

    def test_normal_operation_paper_results(self):
        ecmp, lp = main.solve_case(self.topology, self.demands, "unit-test")
        self.assertAlmostEqual(ecmp.max_utilization * 100, 9.415932006, places=5)
        self.assertAlmostEqual(lp.max_utilization * 100, 5.719569677, places=5)
        self.assertAlmostEqual(ecmp.mean_utilization * 100, 3.588193973, places=5)
        self.assertAlmostEqual(lp.mean_utilization * 100, 3.440738675, places=5)
        self.assertAlmostEqual(
            100 * (lp.weighted_path_cost / ecmp.weighted_path_cost - 1),
            7.302371786,
            places=5,
        )

    def test_traffic_scaling_paper_results(self):
        scaling = main.run_traffic_scaling_experiment(self.topology, self.demands)
        self.assertEqual(scaling["scale"].tolist(), [1, 2, 5, 10, 12])
        expected_ecmp = [9.415932006, 18.831864012, 47.079660030, 94.159320060, 112.991184073]
        expected_lp = [5.719569677, 11.439139253, 28.597847983, 57.195695866, 68.634835019]
        for actual, expected in zip(scaling["ecmp_max_util_pct"], expected_ecmp):
            self.assertAlmostEqual(actual, expected, places=5)
        for actual, expected in zip(scaling["lp_max_util_pct"], expected_lp):
            self.assertAlmostEqual(actual, expected, places=5)

    def test_all_single_link_failure_paper_results(self):
        failures = main.run_single_link_failure_experiment(self.topology, self.demands)
        stats = main.summarize_single_link_failures(failures)
        self.assertEqual(len(failures), 15)
        self.assertEqual(stats["feasible_single_link_failures"], 14)
        self.assertEqual(stats["infeasible_bridge_failures"], 1)
        self.assertEqual(stats["failures_lp_improved"], 13)
        self.assertEqual(stats["failures_tied"], 1)
        self.assertAlmostEqual(stats["mean_relative_reduction_pct"], 35.646798592, places=5)
        self.assertAlmostEqual(stats["median_relative_reduction_pct"], 37.833212657, places=5)
        self.assertEqual(stats["worst_ecmp_failed_link"], "CHINng--NYCMng")

    def test_link_failure_classification(self):
        bridge = self.topology[
            ~(((self.topology.source == "ATLAM5") & (self.topology.target == "ATLAng"))
              | ((self.topology.source == "ATLAng") & (self.topology.target == "ATLAM5")))
        ]
        self.assertFalse(main.nx.is_strongly_connected(main.build_graph(bridge)))
        non_bridge = self.topology[
            ~(((self.topology.source == "NYCMng") & (self.topology.target == "WASHng"))
              | ((self.topology.source == "WASHng") & (self.topology.target == "NYCMng")))
        ]
        self.assertTrue(main.nx.is_strongly_connected(main.build_graph(non_bridge)))


if __name__ == "__main__":
    unittest.main()

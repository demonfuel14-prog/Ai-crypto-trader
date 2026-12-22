import unittest

from pumpfun_radar import (
    as_float,
    flatten_feed,
    merge_rows,
    score_candidate,
    target_stage,
)


class PumpFunRadarTests(unittest.TestCase):
    def test_target_stage_boundaries(self):
        self.assertEqual(target_stage(None), "UNKNOWN")
        self.assertEqual(target_stage(4_999), "LOW_CAP")
        self.assertEqual(target_stage(5_000), "EARLY")
        self.assertEqual(target_stage(60_000), "NEAR_100K")
        self.assertEqual(target_stage(100_000), "HIT_100K")

    def test_as_float_rejects_bad_and_non_finite_values(self):
        self.assertEqual(as_float("12.5"), 12.5)
        self.assertIsNone(as_float("not-a-number"))
        self.assertIsNone(as_float(float("nan")))
        self.assertIsNone(as_float(None))

    def test_screener_rows_are_normalized_from_pass_and_near(self):
        payload = {
            "pass": [{"mint": "A", "symbol": "ALPHA"}],
            "near": [{"mint": "B", "symbol": "BETA"}],
        }
        rows = flatten_feed(payload, "screener")
        self.assertEqual({row["mint"] for row in rows}, {"A", "B"})
        self.assertEqual(
            {row["radar_lane"] for row in rows},
            {"pass", "near"},
        )

    def test_merge_prefers_latest_feed_fields_for_same_mint(self):
        rows = merge_rows(
            ("screener", {"pass": [{"mint": "A", "market_cap_usd": 20_000}]}),
            ("trending", {"new": [{"mint": "A", "net_sol": 42}]}),
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["market_cap_usd"], 20_000)
        self.assertEqual(rows[0]["net_sol"], 42)

    def test_high_quality_candidate_gets_explainable_watch_label(self):
        row = {
            "volume_to_mcap": 3.0,
            "top10_share": 0.18,
            "bundle_share": 0.08,
            "trades_per_s": 2.2,
            "net_sol_6h_or_12h": 44,
            "below_high_pct": 22,
            "bots": "ok",
            "misses": [],
            "marks": {
                "volmc": "ok", "top10": "ok", "bundle": "ok",
                "pace": "ok", "bots": "ok",
            },
        }
        score, label, strengths, risks = score_candidate(row)
        self.assertGreaterEqual(score, 75)
        self.assertEqual(label, "PRIORITY WATCH")
        self.assertGreaterEqual(len(strengths), 5)
        self.assertEqual(risks, [])

    def test_concentrated_supply_is_rejected_even_if_volume_is_high(self):
        row = {
            "volume_to_mcap": 4.0,
            "top10_share": 0.45,
            "bundle_share": 0.08,
            "trades_per_s": 3.0,
            "net_sol_6h_or_12h": 80,
            "bots": "ok",
            "misses": [],
        }
        _, label, _, risks = score_candidate(row)
        self.assertEqual(label, "REJECT / RISK")
        self.assertTrue(any("top 10" in risk for risk in risks))


if __name__ == "__main__":
    unittest.main()

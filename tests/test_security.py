import unittest
from ai_crypto_trader.security import RugCheckClient


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def raise_for_status(self):
        return None
    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, payload):
        self.payload = payload
        self.calls = 0
    def get(self, url, timeout, headers):
        self.calls += 1
        return FakeResponse(self.payload)


class SecurityTests(unittest.TestCase):
    def client(self, payload):
        session = FakeSession(payload)
        client = RugCheckClient(session=session, cache_ttl_seconds=3600,
                                min_request_interval_seconds=0, sleep=lambda _: None)
        return client, session

    def test_low_risk_report_passes_and_is_cached(self):
        client, session = self.client({
            "score_normalised": 12, "lpLockedPct": 80, "risks": [
                {"name": "Minor warning", "level": "warn", "description": "Example"}
            ]
        })
        first = client.check_token("mintA")
        second = client.check_token("mintA")
        self.assertTrue(first.allowed)
        self.assertIs(first, second)
        self.assertEqual(session.calls, 1)

    def test_high_risk_score_is_rejected(self):
        client, _ = self.client({"score_normalised": 70, "lpLockedPct": 90, "risks": []})
        self.assertFalse(client.check_token("mintA").allowed)

    def test_danger_risk_flag_is_rejected(self):
        client, _ = self.client({
            "score_normalised": 10, "lpLockedPct": 90,
            "risks": [{"name": "Freeze authority enabled", "level": "danger",
                       "description": "Authority can freeze tokens"}]
        })
        self.assertFalse(client.check_token("mintA").allowed)

    def test_missing_score_fails_closed(self):
        client, _ = self.client({"risks": [], "lpLockedPct": 100})
        self.assertIsNone(client.check_token("mintA"))

    def test_non_finite_score_fails_closed(self):
        client, _ = self.client({"score_normalised": float("nan"), "lpLockedPct": 100, "risks": []})
        self.assertIsNone(client.check_token("mintA"))

    def test_out_of_range_lp_lock_report_fails_closed(self):
        client, _ = self.client({"score_normalised": 10, "lpLockedPct": float("inf"), "risks": []})
        self.assertIsNone(client.check_token("mintA"))


if __name__ == "__main__":
    unittest.main()

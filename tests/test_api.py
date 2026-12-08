"""API contract / hardening tests (FastAPI TestClient)."""

import unittest
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)
TX = {"transaction_id": "T1", "timestamp": "2026-11-01T10:00:00Z", "source_account": "A",
      "destination_account": "B", "amount": 100.0, "source_record_id": "S1"}


class TestApi(unittest.TestCase):

    def test_bad_timestamp_is_422_not_500(self):
        r = client.post("/api/cases", json={"case_id": "BAD-TS", "title": "t", "transactions": [{**TX, "timestamp": "nope"}]})
        self.assertEqual(r.status_code, 422)

    def test_invalid_case_id_and_empty_case_rejected(self):
        self.assertEqual(client.post("/api/cases", json={"case_id": "../x", "title": "t", "transactions": [TX]}).status_code, 422)
        self.assertEqual(client.post("/api/cases", json={"case_id": "EMPTY", "title": "t", "transactions": []}).status_code, 422)

    def test_perturb_unknown_transaction_is_404(self):
        r = client.post("/api/cases/RT-1042/perturb", json={"excluded_tx_id": "TX-NOPE"})
        self.assertEqual(r.status_code, 404)

    def test_review_decision_is_enumerated(self):
        r = client.post("/api/cases/RT-1042/review", json={"decision": "MAYBE", "analyst_name": "a", "analyst_notes": ""})
        self.assertEqual(r.status_code, 422)

    def test_review_is_chained_into_the_audit_trail(self):
        self.assertEqual(client.post("/api/cases/RT-2091/investigate").status_code, 200)
        r = client.post("/api/cases/RT-2091/review", json={"decision": "INFORMATION_REQUESTED",
                                                           "analyst_name": "Asha", "analyst_notes": "need register"})
        self.assertEqual(r.status_code, 200)
        v = client.get("/api/cases/RT-2091/audit/verify").json()
        self.assertTrue(v["chain_intact"])

    def test_cors_is_not_open_by_default(self):
        r = client.get("/api/health", headers={"Origin": "http://evil.example"})
        self.assertNotIn("access-control-allow-origin", r.headers)

    def test_benchmark_endpoint(self):
        body = client.get("/api/benchmark/run").json()
        self.assertIn("comparative_metrics_table", body)
        self.assertIn("validator_redteam", body)


if __name__ == "__main__":
    unittest.main()

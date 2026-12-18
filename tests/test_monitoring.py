import json
import unittest
from scripts.log_summary import report, LIMITS
from monitoring.thresholds import alerts


def record(i, **values):
    row = dict(
        route="/ask",
        request_id=str(i),
        version="v2",
        registry_version=1,
        ts="2026-12-17T08:30:00+00:00",
        status=200,
        latency_ms=i,
        tokens=10,
        steps=2,
        limited=False,
        tools=["get_order"],
    )
    return json.dumps({**row, **values})


class MonitoringTest(unittest.TestCase):
    def test_rates_and_rank(self):
        rows = [
            record(i, limited=i <= 3, tools=["create_refund"] if i <= 6 else [])
            for i in range(1, 21)
        ]
        result = report(rows)
        self.assertEqual(result["code"], 0)
        stats = result["groups"][0]
        self.assertEqual(stats["p95_ms"], 19)
        self.assertEqual(stats["tokens"], 200)
        self.assertEqual(stats["limited_rate"], 0.15)
        self.assertEqual(stats["refund_rate"], 0.30)
        self.assertEqual(stats["avg_steps"], 2)

    def test_strict_thresholds(self):
        stats = {**LIMITS, "requests": 20}
        self.assertEqual(alerts(stats, LIMITS), [])
        for name in ("error_rate", "limited_rate", "refund_rate", "p95_ms"):
            self.assertEqual(alerts({**stats, name: stats[name] + 0.001}, LIMITS), [name])
        for count, code in [(1, 0), (2, 2)]:
            result = report([record(i, status=503 if i < count else 200) for i in range(20)])
            self.assertEqual(result["code"], code)

    def test_errors(self):
        stats = report([record(i, status=503) for i in range(20)])["groups"][0]
        self.assertEqual(stats["alerts"], ["error_rate"])
        self.assertIsNone(stats["p95_ms"])
        self.assertEqual(report([record(1, status=422)])["groups"][0]["errors"], 0)

    def test_critical(self):
        self.assertEqual(report([record(1)])["code"], 3)
        self.assertEqual(report([record(1)], ["1"])["groups"][0]["alerts"], ["critical"])
        self.assertEqual(report([], ["missing"])["code"], 2)

    def test_isolation(self):
        rows = [
            record(1),
            record(1),
            record(2, registry_version=2),
            record(3, route="/health"),
            "not json",
            record(4, tokens=-1),
            record(5, latency_ms=float("nan")),
        ]
        result = report(rows)
        self.assertEqual(result["duplicates"], 1)
        self.assertEqual(result["malformed"], 3)
        self.assertEqual([r["requests"] for r in result["groups"]], [1, 1])
        self.assertEqual(report([])["code"], 3)

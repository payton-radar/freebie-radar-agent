"""Offline tests: classification, dedupe, connector honesty.

Run: python3 -m unittest discover -s tests -v
"""

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from freebie_radar.agent import FreebieRadarAgent
from freebie_radar.connectors import ConnectorLayer, ConnectorStatus, gateway_call
from freebie_radar.models import Deal, classify_text, score_deal
from freebie_radar.store import Store


class ClassificationTests(unittest.TestCase):
    def test_categories_are_strict(self):
        self.assertEqual(classify_text("7-day free trial of Pro"), "free_trial")
        self.assertEqual(classify_text("$200 free credits for developers"),
                         "free_quota")
        self.assertEqual(classify_text("50% off annual plan"), "paid_deal")
        self.assertEqual(classify_text("Free game to keep this week"),
                         "limited_time_free")
        self.assertEqual(classify_text("Something nice"), "unverified")

    def test_expired_deals_sink(self):
        expired = Deal(title="Old", url="https://example.com/old",
                       source="test", category="limited_time_free",
                       worth="$100", worth_value=100, ends_at="2020-01-01",
                       verified=True)
        self.assertLess(score_deal(expired), -500)


class StoreTests(unittest.TestCase):
    def test_dedupe_by_canonical_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(os.path.join(tmp, "test.db"))
            deal = Deal(title="Game", source="Epic Games Store",
                        url="https://store.epicgames.com/p/game?utm_source=x",
                        category="limited_time_free", verified=True)
            self.assertEqual(store.upsert_deals([deal]), 1)
            again = Deal(title="Game", source="Epic Games Store",
                         url="https://store.epicgames.com/p/game",
                         category="limited_time_free", verified=True)
            self.assertEqual(store.upsert_deals([again]), 0)  # refreshed, not new
            self.assertEqual(len(store.list_deals()), 1)


class _RecordingHandler(BaseHTTPRequestHandler):
    seen_headers = {}

    def do_POST(self):
        type(self).seen_headers = dict(self.headers)
        body = json.dumps({"results": [], "choices": [
            {"message": {"content": "briefing"}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class ConnectorTests(unittest.TestCase):
    def test_gateway_call_sends_no_authorization_header(self):
        server = HTTPServer(("127.0.0.1", 0), _RecordingHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            status = ConnectorStatus(
                "tavily", "connected",
                f"http://127.0.0.1:{server.server_port}/gateway/tavily/conn_test")
            gateway_call(status, "/search", {"query": "free games"})
            headers = {k.lower() for k in _RecordingHandler.seen_headers}
            self.assertNotIn("authorization", headers)
        finally:
            server.shutdown()

    def test_unconnected_connector_refuses_and_falls_back(self):
        status = ConnectorStatus("openrouter", "unavailable", "", "no sprite")
        with self.assertRaises(RuntimeError):
            gateway_call(status, "/chat/completions", {})

    def test_rules_summary_labels_itself(self):
        with tempfile.TemporaryDirectory() as tmp:
            agent = FreebieRadarAgent.__new__(FreebieRadarAgent)
            agent.store = Store(os.path.join(tmp, "test.db"))
            layer = ConnectorLayer.__new__(ConnectorLayer)
            layer.tavily = ConnectorStatus("tavily", "unavailable")
            layer.openrouter = ConnectorStatus("openrouter", "unavailable")
            agent.connectors = layer
            summary, via = agent._summarise([], [], 0)
            self.assertIn("rules fallback", via)
            self.assertIn("nothing claimable", summary)


if __name__ == "__main__":
    unittest.main()

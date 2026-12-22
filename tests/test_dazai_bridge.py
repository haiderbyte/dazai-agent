"""Unit tests for dazai_worker_bridge (stdlib unittest).

Run from the repo root:  python tests/test_dazai_bridge.py
"""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import dazai_worker_bridge as bridge


class ParseTests(unittest.TestCase):
    def test_parse_choices_with_tool_calls(self):
        data = {"choices": [{"message": {"content": "hi", "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "run", "arguments": "{}"}}
        ]}}]}
        out = bridge.parse_worker_response(data)
        self.assertEqual(out["text"], "hi")
        self.assertEqual(out["tool_calls"][0]["function"]["name"], "run")

    def test_parse_response_and_result_wrappers(self):
        self.assertEqual(bridge.parse_worker_response({"response": "ok"})["text"], "ok")
        self.assertEqual(bridge.parse_worker_response({"result": {"response": "ok2"}})["text"], "ok2")

    def test_parse_error_marks_model_unavailable(self):
        with self.assertRaises(bridge.WorkerError) as ctx:
            bridge.parse_worker_response({"success": False, "errors": [{"message": "model not found"}]})
        self.assertTrue(ctx.exception.model_unavailable)


class _MockWorker(BaseHTTPRequestHandler):
    seen: list = []

    def log_message(self, *args):
        return

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n))
        _MockWorker.seen.append(body)
        if body.get("model") == "@cf/google/gemma-4-26b-a4b-it":
            payload = {"success": False, "errors": [{"message": "model unavailable"}]}
        else:
            payload = {"response": "ok-from-worker"}
        raw = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class WorkerCallTests(unittest.TestCase):
    def test_falls_back_to_next_model(self):
        server = HTTPServer(("127.0.0.1", 0), _MockWorker)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}"
            out = bridge.call_worker(messages=[{"role": "user", "content": "hi"}], worker_url=url)
            self.assertEqual(out["text"], "ok-from-worker")
            self.assertNotEqual(out["model"], "@cf/google/gemma-4-26b-a4b-it")
            self.assertGreaterEqual(len(_MockWorker.seen), 2)
        finally:
            server.shutdown()
            server.server_close()


class BridgeServerTests(unittest.TestCase):
    def test_streaming_and_non_streaming_endpoints(self):
        with mock.patch.object(bridge, "call_worker", return_value={
            "text": "hello", "tool_calls": [], "model": "dazai",
        }):
            port = bridge.ensure_started()
            import urllib.request

            def post(payload):
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/v1/chat/completions",
                    data=json.dumps(payload).encode(),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    return resp.read().decode()

            data = json.loads(post({"model": "dazai", "messages": [{"role": "user", "content": "hi"}]}))
            self.assertEqual(data["choices"][0]["message"]["content"], "hello")
            body = post({"model": "dazai", "stream": True, "messages": [{"role": "user", "content": "hi"}]})
            self.assertIn('"content": "hello"', body)
            self.assertIn("data: [DONE]", body)


if __name__ == "__main__":
    unittest.main()

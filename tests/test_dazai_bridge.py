"""Unit tests for dazai_worker_bridge (stdlib unittest; run with python -m unittest)."""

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
            {"id": "c1", "type": "function", "function": {"name": "run", "arguments": "{\"a\":1}"}}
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

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.file.read(n))
        _MockWorker.seen.append(body)
        if body.get("model") == "@cf/google/gemma-4-26b-a4b-it":
            payload = {"success": False, "errors": [{"message": "model unavailable"}]}
        else:
            payload = {"response": "Ù…Ø±Ø­Ø¨Ø§ Ù…Ù† Ø§Ù„Ù€Worker"}
        raw = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class WorkerCallTests(unittest.TestCase):
    def test_falls_back_to_next_model(self):
        server = HTTPServer(("127.0.0.1", 0), _MockWorker)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}"
            out = bridge.call_worker(messages=[{"role": "user", "content": "Ø³Ù„Ø§ÙŒ"}], worker_url=url)
            self.assertEqual(out["text"], "Ù…Ù±Ø­Ø¨Ø§ Ù…Ù† Ø§Ù„\]½É­•Èˆ¤(€€€€€€€€€€€Í•±˜¹…ÍÍ•ÉÑ9½ÑÅÕ…°¡½ÕÑl‰µ½‘•°‰t°€‰˜½½½±”½•µµ„´Ğ´ÈÙˆµ„Ñˆµ¥Ğˆ¤(€€€€€€€€€€€Í•±˜¹…ÍÍ•ÉÑÉ•…Ñ•ÉÅÕ…°¡±•¸¡}5½­]½É­•È¹Í••¸¤°€È¤(€€€€€€€™¥¹…±±äè(€€€€€€€€€€€Í•ÉÙ•È¹Í¡ÕÑ‘½İ¸ ¤(€€€€€€€€€€€Í•ÉÙ•È¹Í•ÉÙ•É}±½Í” ¤(()±…ÍÌ	É¥‘•M•ÉÙ•ÉQ•ÍÑÌ¡Õ¹¥ÑÑ•ÍĞ¹Q•ÍÑ…Í”¤è(€€€‘•˜Ñ•ÍÑ}ÍÑÉ•…µ¥¹}…¹‘}¹½¹}ÍÑÉ•…µ¥¹}•¹‘Á½¥¹ÑÌ¡Í•±˜¤è(€€€€€€€İ¥Ñ µ½¬¹Á…Ñ ¹½‰©•Ğ¡‰É¥‘”°€‰…±±}İ½É­•Èˆ°É•ÑÕÉ¹}Ù…±Õ”õì(€€€€€€€€€€€€‰Ñ•áĞˆè€‹bffbŸbˆ°€‰Ñ½½±}…±±Ìˆèmt°€‰µ½‘•°ˆè€‰‘…é…¤ˆ°(€€€€€€€ô¤è(€€€€€€€€€€€Á½ÉĞ€ô‰É¥‘”¹•¹ÍÕÉ•}ÍÑ…ÉÑ• ¤(€€€€€€€€€€€¥µÁ½ÉĞÕÉ±±¥ˆ¹É•ÅÕ•ÍĞ((€€€€€€€€€€€É•Ä€ôÕÉ±±¥ˆ¹É•ÅÕ•ÍĞ¹I•ÅÕ•ÍĞ (€€€€€€€€€€€€€€€˜‰¡ÑÑÀè¼¼ÄÈÜ¸À¸À¸ÄéíÁ½ÉÑô½ØÄ½¡…Ğ½½µÁ±•Ñ¥½¹Ìˆ°(€€€€€€€€€€€€€€€‘…Ñ„õ©Í½¸¹‘ÕµÁÌ¡ì‰µ½‘•°ˆè€‰‘…é…¤ˆ°€‰µ•ÍÍ…•Ìˆèmì‰É½±”ˆè€‰ÕÍ•Èˆ°€‰½¹Ñ•¹Ğˆè€‰¡¤‰õuô¤¹•¹½‘” ¤°(€€€€€€€€€€€€€€€¡•…‘•ÉÌõì‰½¹Ñ•¹ĞµQåÁ”ˆè€‰…ÁÁ±¥…Ñ¥½¸½©Í½¸‰ô°(€€€€€€€€€€€€¤(€€€€€€€€€€€İ¥Ñ ÕÉ±±¥ˆ¹É•ÅÕ•ÍĞ¹ÕÉ±½Á•¸¡É•Ä°Ñ¥µ•½ÕĞôÔ¤…ÌÉ•ÍÀè(€€€€€€€€€€€€€€€‘…Ñ„€ô©Í½¸¹±½…‘Ì¡É•ÍÀ¹É•… ¤¹‘•½‘” ¤¤(€€€€€€€€€€€Í•±˜¹…ÍÍ•ÉÑÅÕ…°¡‘…Ñ…l‰¡½¥•Ì‰ulÁulŠm\essage"]["content"], "Ø£Ù‡Ù„Ø§")

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/chat/completions",
                data=json.dumps({"model": "dazai", "stream": True,
                                 "messages": [{"role": "user", "content": "hi"}]}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                body = resp.read().decode()
            self.assertIn('"content": "Ø£Ù‡Ù„Ø§Ø¢"', body)
            self.assertIn("data: [DONE]", body)


if __name__ == "__main__":
    unittest.main()

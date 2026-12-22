"""Local OpenAI-compatible bridge for the Dazai Cloudflare Worker.

The public Worker (https://dazai-chat.dzarix34.workers.dev) speaks a small JSON
contract: ``POST <worker>/chat`` with ``{"messages", "model", "tools",
"temperature"}`` and returns ``{"response": ...}`` or ``{"choices": [...]}``.
Hermes' provider transport speaks OpenAI ``/v1/chat/completions`` (streaming
included). This module runs a tiny loopback HTTP server that translates between
the two, so the ``dazai`` provider plug-in can use the standard OpenAI client
with no API key and no extra process to start by hand.

Pure standard library. Import-safe; the server starts lazily via
:func:`ensure_started` (called by the ``dazai`` provider profile).
"""

from __future__ import annotations

import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

WORKER_URL = os.environ.get("DAZAI_WORKER_URL", "https://dazai-chat.dzarix34.workers.dev").rstrip("/")
DEFAULT_MODEL = "@cf/google/gemma-4-26b-a4b-it"
FALLBACK_MODELS = (
    "@cf/meta/llama-3.1-8b-instruct",
    "@cf/zai-org/glm-4.7-flash",
)
BRIDGE_HOST = "127.0.0.1"
_DEFAULT_PORT = int(os.environ.get("DAZAI_BRIDGE_PORT", "8790"))

_lock = threading.Lock()
_server: ThreadingHTTPServer | None = None
_port: int | None = None


class WorkerError(RuntimeError):
    """The Worker rejected the request or could not be reached."""

    def __init__(self, message: str, *, model_unavailable: bool = False):
        super().__init__(message)
        self.model_unavailable = model_unavailable


def _looks_unavailable(text: str) -> bool:
    low = (text or "").lower()
    return any(hit in low for hit in (
        "not available", "unavailable", "not found", "no such", "invalid model",
        "unknown model", "no model", "not allowed", "not enabled", "access to",
        "no access", "not have access", "entitle", "unsupported model",
    ))


def _content_to_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("text") or item.get("content") or item.get("message") or ""))
        return "".join(parts)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("content") or value.get("message") or "")
    return str(value)


def _tool_calls_from(value: Any) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    if not isinstance(value, list):
        return calls
    for raw in value:
        if not isinstance(raw, dict):
            continue
        fn = raw.get("function") if isinstance(raw.get("function"), dict) else raw
        name = str(fn.get("name") or raw.get("name") or "").strip()
        if not name:
            continue
        args = fn.get("arguments") if "arguments" in fn else fn.get("args", raw.get("args", {}))
        if isinstance(args, str):
            arguments = args
        else:
            try:
                arguments = json.dumps(args if args is not None else {}, ensure_ascii=False)
            except (TypeError, ValueError):
                arguments = "{}"
        calls.append({
            "id": str(raw.get("id") or f"call_{uuid.uuid4().hex[:12]}"),
            "type": "function",
            "function": {"name": name, "arguments": arguments},
        })
    return calls


def parse_worker_response(data: Any) -> dict[str, Any]:
    """Normalize every response shape the Worker (or Workers AI) may return.

    Returns ``{"text": str, "tool_calls": list[openai tool_call]}``.
    Raises :class:`WorkerError` when the payload reports a failure.
    """
    if isinstance(data, str):
        return {"text": data.strip(), "tool_calls": []}
    if isinstance(data, list):
        text = ""
        calls: list[dict[str, Any]] = []
        for item in data:
            sub = parse_worker_response(item)
            text += sub["text"]
            calls.extend(sub["tool_calls"])
        return {"text": text.strip(), "tool_calls": calls}
    if not isinstance(data, dict):
        return {"text": "", "tool_calls": []}

    err = data.get("error")
    if data.get("success") is False or (err and not any(k in data for k in ("response", "result", "choices"))):
        msg = _content_to_text(err) or _content_to_text(data.get("errors")) or "Worker error"
        raise WorkerError(f"Dazai Worker rejected the request: {msg}", model_unavailable=_looks_unavailable(msg))

    node: Any = data
    if isinstance(node.get("result"), dict) and node.get("choices") is None and "response" not in node:
        node = node["result"]

    choices = node.get("choices") if isinstance(node, dict) else None
    if isinstance(choices, list) and choices:
        first = choices[0] if isinstance(choices[0], dict) else {}
        msg = first.get("message") if isinstance(first.get("message"), dict) else first
        text = _content_to_text(msg.get("content") if isinstance(msg, dict) else "")
        if not text and isinstance(first, dict):
            text = _content_to_text(first.get("text") or first.get("response"))
        calls = _tool_calls_from(msg.get("tool_calls") if isinstance(msg, dict) else None)
        if not calls and isinstance(first, dict):
            calls = _tool_calls_from(first.get("tool_calls"))
        return {"text": (text or "").strip(), "tool_calls": calls}

    for key in ("response", "text", "content", "output_text", "output"):
        if key in node:
            return {
                "text": _content_to_text(node.get(key)).strip(),
                "tool_calls": _tool_calls_from(node.get("tool_calls")),
            }
    if isinstance(node.get("result"), str):
        return {"text": node["result"].strip(), "tool_calls": []}
    if isinstance(node.get("message"), (str, dict, list)):
        msg = node["message"]
        text = _content_to_text(msg)
        calls = _tool_calls_from(node.get("tool_calls")) if isinstance(msg, dict) else []
        return {"text": text.strip(), "tool_calls": calls}
    return {"text": "", "tool_calls": []}


def _clean_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        item: dict[str, Any] = {"role": msg.get("role") or "user"}
        content = msg.get("content")
        item["content"] = _content_to_text(content) if not isinstance(content, list) else content
        for key in ("name", "tool_call_id", "tool_calls"):
            if key in msg and msg[key] is not None:
                item[key] = msg[key]
        out.append(item)
    return out


def call_worker(
    *,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    model: str | None = None,
    temperature: float | None = None,
    timeout: float = 180.0,
    worker_url: str | None = None,
) -> dict[str, Any]:
    """POST to the Worker's /chat endpoint, trying the known Workers AI models."""
    base = (worker_url or os.environ.get("DAZAI_WORKER_URL") or WORKER_URL).rstrip("/")
    candidates: list[str] = []
    requested = (model or "").strip()
    if requested and requested not in {"dazai", "dazai-agent", "default"}:
        candidates.append(requested)
    for candidate in (DEFAULT_MODEL, *FALLBACK_MODELS):
        if candidate not in candidates:
            candidates.append(candidate)

    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    token = os.environ.get("DAZAI_WORKER_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    payload_messages = _clean_messages(messages)
    last_error: WorkerError | None = None
    for candidate in candidates:
        payload: dict[str, Any] = {
            "messages": payload_messages,
            "model": candidate,
            "temperature": 0.35 if temperature is None else temperature,
        }
        if tools:
            payload["tools"] = tools
        req = urllib.request.Request(
            base + "/chat",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            parsed = parse_worker_response(data)
        except WorkerError as exc:
            last_error = exc
            if exc.model_unavailable:
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise WorkerError(f"could not reach the Dazai Worker at {base}: {exc}") from exc
        except (ValueError, json.JSONDecodeError) as exc:
            raise WorkerError(f"the Dazai Worker returned invalid JSON: {exc}") from exc
        if parsed["text"] or parsed["tool_calls"]:
            parsed["model"] = candidate
            return parsed
        last_error = WorkerError(f"empty response from the Dazai Worker with model {candidate}", model_unavailable=True)
    raise last_error or WorkerError("the Dazai Worker did not answer")


def _completion_object(parsed: dict[str, Any], requested_model: str) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "assistant", "content": parsed.get("text") or None}
    calls = parsed.get("tool_calls") or []
    if calls:
        message["content"] = parsed.get("text") or None
        message["tool_calls"] = calls
    finish_reason = "tool_calls" if calls else "stop"
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": parsed.get("model") or requested_model or "dazai",
        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def _sse_chunks(parsed: dict[str, Any], requested_model: str) -> list[str]:
    cid = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    model = parsed.get("model") or requested_model or "dazai"
    calls = parsed.get("tool_calls") or []
    text = parsed.get("text") or ""
    events: list[dict[str, Any]] = []

    def chunk(delta: dict[str, Any], finish_reason: str | None = None) -> dict[str, Any]:
        return {
            "id": cid,
            "object": "chat.completion.chunk",
            "created": created,
            "model": model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
        }

    if calls:
        events.append(chunk({"role": "assistant", "content": text or None}))
        for index, call in enumerate(calls):
            events.append(chunk({
                "tool_calls": [{
                    "index": index,
                    "id": call["id"],
                    "type": "function",
                    "function": {
                        "name": call["function"]["name"],
                        "arguments": call["function"]["arguments"],
                    },
                }],
            }))
        events.append(chunk({}, "tool_calls"))
    else:
        events.append(chunk({"role": "assistant", "content": text}))
        events.append(chunk({}, "stop"))

    lines = [f"data: {json.dumps(event, ensure_ascii=False)}\n\n" for event in events]
    lines.append("data: [DONE]\n\n")
    return lines


class _Handler(BaseHTTPRequestHandler):
    server_version = "DazaiWorkerBridge/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:  # keep the terminal quiet
        return

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        if self.path.rstrip("/") in ("/health", "/v1/models", "/models"):
            if self.path.rstrip("/") == "/health":
                self._send_json(200, {"ok": True, "worker": WORKER_URL})
            else:
                self._send_json(200, {
                    "object": "list",
                    "data": [{"id": "dazai", "object": "model", "owned_by": "dazai"}],
                })
            return
        self._send_json(404, {"error": {"message": "not found"}})

    def do_POST(self) -> None:  # noqa: N802
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self._send_json(404, {"error": {"message": "not found"}})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": {"message": f"invalid JSON: {exc}"}})
            return

        stream = bool(payload.get("stream"))
        requested_model = str(payload.get("model") or "dazai")
        try:
            parsed = call_worker(
                messages=payload.get("messages") or [],
                tools=payload.get("tools"),
                model=requested_model,
                temperature=payload.get("temperature"),
            )
        except WorkerError as exc:
            status = 503 if "reach" in str(exc) else 502
            self._send_json(status, {"error": {"message": str(exc), "type": "worker_error"}})
            return

        if not stream:
            self._send_json(200, _completion_object(parsed, requested_model))
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        for line in _sse_chunks(parsed, requested_model):
            self.wfile.write(line.encode("utf-8"))
        self.wfile.flush()


def _ping(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://{BRIDGE_HOST}:{port}/health", timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return bool(data.get("ok"))
    except Exception:
        return False


def bridge_base_url() -> str:
    ensure_started()
    return f"http://{BRIDGE_HOST}:{_port}/v1"


def ensure_started() -> int:
    """Start the loopback bridge once per process; returns its port."""
    global _server, _port
    if _server is not None and _port:
        return _port
    with _lock:
        if _server is not None and _port:
            return _port
        port = _DEFAULT_PORT
        try:
            httpd = _PortServer((BRIDGE_HOST, port), _Handler)
        except OSError:
            if _ping(port):
                _port = port
                return port
            httpd = _PortServer((BRIDGE_HOST, 0), _Handler)
            port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, name="dazai-worker-bridge", daemon=True)
        thread.start()
        _server = httpd
        _port = port
        return port


class _PortServer(ThreadingHTTPServer):
    """ThreadingHTTPServer with a fast bind and clean address reuse."""

    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    port = ensure_started()
    print(f"Dazai Worker bridge listening on http://{BRIDGE_HOST}:{port}/v1 (worker: {WORKER_URL})")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

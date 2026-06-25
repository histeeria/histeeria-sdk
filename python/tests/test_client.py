from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from histeeria import Histeeria, __version__

received: list[dict] = []


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        received.append(
            {
                "path": self.path,
                "auth": self.headers.get("Authorization"),
                "json": json.loads(body),
            }
        )
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"decision_id": "00000000-0000-0000-0000-000000000000", "queued": true}')

    def log_message(self, *args):  # silence test server logs
        pass


@pytest.fixture()
def server():
    received.clear()
    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address
    yield f"http://{host}:{port}"
    httpd.shutdown()


def test_observe_sends_decision(server):
    client = Histeeria(api_key="hst_live_test", base_url=server)
    client.observe(
        input=[{"role": "user", "content": "hi"}],
        output="hello",
        agent_id="agent_001",
        session_id="sess_abc",
        domain="customer_support",
        input_tokens=3,
        output_tokens=1,
    )
    client.flush(timeout=3)
    client.close()

    assert len(received) == 1
    item = received[0]
    assert item["path"] == "/v1/ingest"
    assert item["auth"] == "Bearer hst_live_test"
    assert item["json"]["agent_id"] == "agent_001"
    assert item["json"]["output"] == "hello"
    assert item["json"]["sdk_version"] == __version__


def test_trace_emits_single_decision(server):
    client = Histeeria(api_key="hst_live_test", base_url=server)
    with client.trace(agent_id="a1", session_id="s1", domain="general") as trace:
        trace.step("research", input={"q": "x"}, output="found")
        trace.step("answer", input="found", output="final answer")
        trace.complete(final_output="final answer", resolved=True)
    client.flush(timeout=3)
    client.close()

    assert len(received) == 1
    body = received[0]["json"]
    assert body["output"] == "final answer"
    assert body["metadata"]["resolved"] is True
    assert len(body["metadata"]["steps"]) == 2


def test_disabled_without_key():
    client = Histeeria(api_key="", base_url="http://127.0.0.1:1")
    # Should not raise and should silently no-op.
    client.observe(input=[], output="x")
    client.flush(timeout=0.1)
    client.close()


def test_never_raises_on_bad_host():
    client = Histeeria(api_key="hst_live_test", base_url="http://127.0.0.1:1")
    client.observe(input=[], output="x")
    client.flush(timeout=1)
    client.close()

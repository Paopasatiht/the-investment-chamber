import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from investment_chamber.local_probe import probe, request


def test_external_endpoint_rejected():
    with pytest.raises(ValueError):
        request("https://example.org/v1/models")


def test_loopback_probe():
    responses = [
        {"content": "กำไรต่อหุ้นเป็นตัวชี้วัด"},
        {
            "content": json.dumps(
                {"quarter": "Q2", "eps_non_gaap": 1.05, "adjusted_eps_estimate": 1.01}
            )
        },
        {
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "calculate_earnings_surprise",
                        "arguments": '{"quarter":"Q2"}',
                    },
                }
            ]
        },
        {"content": "สูงกว่าคาด 3.96%"},
    ]
    bodies = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"choices": [{"message": responses.pop(0)}]}).encode())

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            result = probe(f"http://127.0.0.1:{server.server_port}/v1", "simulated")
        finally:
            server.shutdown()
            worker.join()
    assert all(c["ok"] for c in result["checks"].values())
    assert bodies[1]["response_format"]["type"] == "json_schema"
    assert json.loads(bodies[3]["messages"][-1]["content"]) == {"eps_surprise_pct": 3.96}
    assert bodies[3]["messages"][-1]["tool_call_id"] == "c1"


def test_bad_responses(monkeypatch):
    def fake(*args, **kwargs):
        return {"choices": [{"message": {"content": "not valid", "tool_calls": []}}]}

    monkeypatch.setattr("investment_chamber.local_probe.request", fake)
    assert not any(c["ok"] for c in probe("http://localhost:8080/v1", "fake")["checks"].values())

"""Run one factory-built agent as a small HTTP service.

The ch3_experiment DAG starts this in place of a playground agent's command for
every agent listed in agents.toml:

    python /ch3/agents/serve.py --agent summary --run-id <run_id>

    GET  /healthz  -> {"agent", "run_id", "spec"}
    POST /ask      {"message": "..."} -> {"response": "..."}

Every completion is logged by factory.Agent to <log-dir>/<agent>-<run_id>.jsonl.
"""

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from factory import Agent, load_specs  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--agent", required=True)
p.add_argument("--run-id", required=True)
p.add_argument("--log-dir", type=Path, default=Path("/traces"))
p.add_argument("--port", type=int, default=8080)
a = p.parse_args()

specs = load_specs()
if a.agent not in specs:
    sys.exit(f"agent {a.agent!r} is not in agents.toml (have: {', '.join(specs)})")
agent = Agent(specs[a.agent], a.run_id, a.log_dir)


class Handler(BaseHTTPRequestHandler):
    def _reply(self, code: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/healthz":
            self._reply(200, {"agent": a.agent, "run_id": a.run_id, "spec": agent.spec.fingerprint()})
        else:
            self._reply(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/ask":
            return self._reply(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            message = body["message"]
        except (ValueError, KeyError, TypeError):
            return self._reply(400, {"error": 'expected JSON {"message": "..."}'})
        self._reply(200, {"response": agent.ask(message)})


print(f"{a.agent} run_id={a.run_id} spec={agent.spec.fingerprint()} listening on :{a.port}", flush=True)
ThreadingHTTPServer(("0.0.0.0", a.port), Handler).serve_forever()

"""Start the agents for one run and send a test message.

    python agents/run.py --run-id test-1
    python agents/run.py --run-id test-1 --agent summary --message "late check-in"
    python agents/run.py --run-id test-1 --config agents.example.toml --agent billing_agent
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from factory import build_agents  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--run-id", required=True)
p.add_argument("--agent", default=None, help="default: the first agent in the config")
p.add_argument("--config", type=Path, default=None, help="agents TOML (default: agents/agents.toml)")
p.add_argument("--message", default="Write guest notes for: window seat, late check-in.")
p.add_argument("--log-dir", type=Path, default=Path("traces"))
a = p.parse_args()

agents = build_agents(a.run_id, a.log_dir, **({"config": a.config} if a.config else {}))
for name, agent in agents.items():
    print(f"{name}: service={agent.spec.service} model={agent.spec.model} seed={agent.spec.seed} "
          f"max_tokens={agent.spec.max_tokens} spec={agent.spec.fingerprint()}")
target = a.agent or next(iter(agents))
if target not in agents:
    sys.exit(f"agent {target!r} is not in the config (have: {', '.join(agents)})")
print(agents[target].ask(a.message))
for agent in agents.values():
    agent.close()
